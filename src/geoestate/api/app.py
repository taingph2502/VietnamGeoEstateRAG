"""Các endpoint. Mọi lỗi trả về `{"code", "message"}`, `message` viết cho người dùng cuối."""

import json
import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
import psycopg
from fastapi import FastAPI, HTTPException, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse

from geoestate.api.backend import Backend
from geoestate.api.schemas import (
    MAX_ID,
    ChatRequest,
    DetailOut,
    ErrorOut,
    FiltersOut,
    RelatedOut,
    SearchOut,
    SearchRequest,
)
from geoestate.chat.agent import Done, Event, Failed, Found, Message, Searching, Text, reply
from geoestate.chat.provider import PROVIDERS, Credentials, LlmClient, LlmError
from geoestate.chat.tools import TOOLS
from geoestate.config import get_settings
from geoestate.search.related import GraphPicture

logger = logging.getLogger(__name__)

ListingId = Annotated[int, Path(ge=1, le=MAX_ID)]
_LLM_STATUS = {"llm_quota": 429, "llm_unavailable": 502, "llm_rejected": 502}


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"code": code, "message": message}, status)


def _credentials(request: Request) -> Credentials:
    """Khóa đi trong header, vì phần thân yêu cầu sai sẽ bị chép lại trong lỗi và log."""
    return Credentials.create(
        request.headers.get("x-llm-provider", ""),
        request.headers.get("x-llm-key", ""),
        request.headers.get("x-llm-model", ""),
    )


def _event(event: Event) -> str:
    """Một sự kiện SSE: `status`, `search`, `text`, `done` hoặc `error`."""
    match event:
        case Searching(query):
            name, data = "status", {"query": query}
        case Found(response):
            name, data = "search", SearchOut.of(response).model_dump(mode="json")
        case Text(text):
            name, data = "text", {"text": text}
        case Done(cited):
            name, data = "done", {"cited": cited}
        case Failed(code, message):
            name, data = "error", {"code": code, "message": message}
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def create_app(
    backend: Backend | None = None, llm_transport: httpx.BaseTransport | None = None
) -> FastAPI:
    """`backend` và `llm_transport` để test thay dịch vụ thật."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.backend = backend or Backend(get_settings())
        yield
        app.state.backend.close()

    app = FastAPI(
        title="VietnamGeoEstateRAG",
        lifespan=lifespan,
        responses={status: {"model": ErrorOut} for status in (422, 503)},
    )

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        places = sorted({".".join(map(str, e["loc"][1:])) or "yêu cầu" for e in error.errors()})
        return _error(422, "invalid_request", f"Dữ liệu không hợp lệ: {', '.join(places)}")

    @app.exception_handler(HTTPException)
    def refused(_: Request, error: HTTPException) -> JSONResponse:
        return _error(error.status_code, **error.detail)

    @app.exception_handler(LlmError)
    def llm_failed(_: Request, error: LlmError) -> JSONResponse:
        return _error(_LLM_STATUS.get(error.code, 400), error.code, error.message)

    @app.exception_handler(psycopg.Error)
    def database_failed(_: Request, error: psycopg.Error) -> JSONResponse:
        # Không ghi nội dung lỗi: nó có thể chứa dữ liệu của câu truy vấn.
        logger.error("PostgreSQL lỗi: %s", type(error).__name__)
        return _error(503, "search_unavailable", "Cơ sở dữ liệu đang tắt hoặc chưa có dữ liệu.")

    def current(request: Request) -> Backend:
        return request.app.state.backend

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    def ready(request: Request) -> JSONResponse:
        """200 khi tìm được tin, kể cả lúc đồ thị hoặc embedding đang tắt."""
        status = current(request).status()
        return JSONResponse(
            {
                "ready": status["postgres"],
                "degraded": [name for name, is_up in status.items() if not is_up],
            },
            200 if status["postgres"] else 503,
        )

    @app.get("/filters")
    def filters(request: Request) -> FiltersOut:
        with current(request).service() as service:
            return FiltersOut.of(current(request).directory, PROVIDERS, service.data_date)

    @app.post("/search")
    def search(request: Request, body: SearchRequest) -> SearchOut:
        try:
            chosen = body.filters.conditions(current(request).directory)
        except ValueError as error:
            detail = {"code": "invalid_request", "message": str(error)}
            raise HTTPException(422, detail) from error
        with current(request).service() as service:
            response = service.search(body.query, chosen, body.limit, removed=body.removed)
        return SearchOut.of(response, chosen)

    @app.get("/listings/{listing_id}", responses={404: {"model": ErrorOut}})
    def listing(request: Request, listing_id: ListingId) -> DetailOut:
        with current(request).service() as service:
            return DetailOut.of(_detail(service, listing_id), service.data_date)

    @app.get("/listings/{listing_id}/related", responses={404: {"model": ErrorOut}})
    def related(request: Request, listing_id: ListingId) -> RelatedOut:
        with current(request).service() as service:
            _detail(service, listing_id)
            return RelatedOut.of(service.related(listing_id), service.data_date)

    @app.get("/listings/{listing_id}/graph", responses={404: {"model": ErrorOut}})
    def graph(request: Request, listing_id: ListingId) -> GraphPicture:
        with current(request).service() as service:
            _detail(service, listing_id)
            return service.picture(listing_id)

    @app.post("/llm/check")
    def check(request: Request) -> dict[str, str]:
        """Gọi thử nhà cung cấp bằng khóa trong header."""
        credentials = _credentials(request)
        with LlmClient(credentials, llm_transport) as llm:
            llm.check(TOOLS)
        return {"provider": credentials.provider, "model": credentials.model}

    @app.post("/chat")
    def chat(request: Request, body: ChatRequest) -> StreamingResponse:
        """Trả lời dạng SSE. Sự kiện cuối luôn là `done` hoặc `error`."""
        credentials = _credentials(request)
        history = [Message(m.role, m.content) for m in body.messages]

        def events() -> Iterator[str]:
            try:
                with (
                    current(request).service() as service,
                    LlmClient(credentials, llm_transport) as llm,
                ):
                    for event in reply(service, llm, history, body.listing_ids):
                        yield _event(event)
            except psycopg.Error:
                yield _event(Failed("search_unavailable", "Dịch vụ tìm kiếm đang tắt."))
            except Exception:
                # Đã gửi mã 200 nên không báo lỗi bằng HTTP được nữa.
                logger.exception("Chat dừng giữa chừng")
                yield _event(Failed("internal", "Có lỗi khi trả lời, hãy thử lại."))

        return StreamingResponse(
            events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"}
        )

    return app


def _detail(service, listing_id: int):
    if detail := service.details([listing_id]).get(listing_id):
        return detail
    raise HTTPException(404, {"code": "not_found", "message": "Không tìm thấy tin này."})
