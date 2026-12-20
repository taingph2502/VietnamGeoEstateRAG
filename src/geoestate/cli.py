"""Lệnh `geoestate`."""

import argparse
import json
import sys
from pathlib import Path

import neo4j
import psycopg
import uvicorn

from geoestate.api.app import create_app
from geoestate.chat.agent import Done, Failed, Found, Message, Searching, Text, reply
from geoestate.chat.provider import PROVIDERS, Credentials, LlmClient, LlmError
from geoestate.config import Settings, get_settings
from geoestate.embedding import Embedder, EmbeddingError
from geoestate.evaluation import judging
from geoestate.evaluation.conversations import load_scenarios, run_scenarios
from geoestate.evaluation.conversations import render as render_conversations
from geoestate.evaluation.labels import Corpus
from geoestate.evaluation.questions import SPLITS, EvaluationError, load_questions
from geoestate.evaluation.report import Context, render
from geoestate.evaluation.run import evaluate
from geoestate.graph import open_graph
from geoestate.pipeline.build import build
from geoestate.pipeline.models import PipelineError
from geoestate.pipeline.prepare import prepare
from geoestate.search.rank import Weights
from geoestate.search.service import Mode, SearchService, open_service


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="geoestate")
    commands = parser.add_subparsers(required=True)

    data = commands.add_parser("data", help="Dữ liệu").add_subparsers(required=True)
    prepare_command = data.add_parser("prepare", help="Chép dữ liệu thô từ dự án cũ")
    prepare_command.add_argument("--source", type=Path, default=Path("references/CS2307"))
    prepare_command.set_defaults(run=_prepare)
    build_command = data.add_parser("build", help="Dựng lại cơ sở dữ liệu")
    build_command.add_argument("--sample", action="store_true", help="Dùng data/sample")
    build_command.set_defaults(run=_build)

    search_command = commands.add_parser("search", help="Tìm tin bằng một câu tiếng Việt")
    search_command.add_argument("query")
    search_command.add_argument("--mode", type=Mode, choices=list(Mode), default=Mode.HYBRID_GRAPH)
    search_command.add_argument("--limit", type=int, default=5)
    search_command.set_defaults(run=_search)

    evaluate_command = commands.add_parser("evaluate", help="Đo chất lượng tìm kiếm")
    evaluate_command.add_argument(
        "--split",
        choices=list(SPLITS),
        default="dev",
        help="test, extended, round2 và round3 chỉ chạy khi chốt mốc",
    )
    evaluate_command.add_argument("--directory", type=Path, default=Path("evaluation"))
    evaluate_command.set_defaults(run=_evaluate)

    judge_command = commands.add_parser("judge", help="Chấm bổ sung theo evaluation/judging.md")
    judge_command.add_argument(
        "action", choices=["sheet", "report"], help="sheet: xuất bảng chấm; report: tính điểm"
    )
    judge_command.add_argument("--directory", type=Path, default=Path("evaluation"))
    judge_command.set_defaults(run=_judge)

    serve_command = commands.add_parser("serve", help="Chạy API")
    serve_command.add_argument("--host", default="127.0.0.1")
    serve_command.add_argument("--port", type=int, default=58000)
    serve_command.set_defaults(run=_serve)

    openapi_command = commands.add_parser("openapi", help="Ghi hợp đồng API cho web")
    openapi_command.add_argument("--path", type=Path, default=Path("web/openapi.json"))
    openapi_command.set_defaults(run=_openapi)

    chat_command = commands.add_parser("chat", help="Thử chat bằng khóa AI trong .env")
    chat_command.add_argument("question", nargs="?", help="Bỏ trống để trò chuyện nhiều lượt")
    chat_command.add_argument(
        "--check", action="store_true", help="Chạy evaluation/conversations.json và ghi báo cáo"
    )
    chat_command.add_argument("--directory", type=Path, default=Path("evaluation"))
    chat_command.set_defaults(run=_chat)
    return parser


def _prepare(arguments: argparse.Namespace, settings: Settings) -> None:
    count = prepare(arguments.source, settings.data_dir / "raw")
    print(f"Đã chép {count} dòng tin vào {settings.data_dir / 'raw'}.")


def _build(arguments: argparse.Namespace, settings: Settings) -> None:
    build(settings, arguments.sample, lambda line: print(line, flush=True))


def _search(arguments: argparse.Namespace, settings: Settings) -> None:
    with (
        psycopg.connect(settings.postgres_dsn, autocommit=True) as connection,
        open_graph(settings) as driver,
    ):
        service = open_service(connection, Embedder(settings), settings.data_dir, driver)
        response = service.search(arguments.query, limit=arguments.limit, mode=arguments.mode)
    print("Hiểu là: " + ("; ".join(c.label for c in response.conditions) or "không có điều kiện"))
    for change in response.relaxations:
        print(f"Đã nới: {change}")
    for note in response.notes:
        print(f"Lưu ý: {note}")
    for component in response.degraded:
        print(f"Đang tắt: {component}")
    for position, result in enumerate(response.results, start=1):
        print(f"\n{position}. {result.listing.title}\n   {result.explanation.text}")
        print(f"   {result.listing.source_url}")
    print(f"\n{len(response.results)} tin, dữ liệu ngày {response.data_date}.")


def _evaluate(arguments: argparse.Namespace, settings: Settings) -> None:
    questions = load_questions(arguments.directory / SPLITS[arguments.split])
    embedder = Embedder(settings)
    weights = Weights()
    with (
        psycopg.connect(settings.postgres_dsn, autocommit=True) as connection,
        open_graph(settings) as driver,
    ):
        input_hash = connection.execute("SELECT input_hash FROM build_info").fetchone()[0]
        service = open_service(connection, embedder, settings.data_dir, driver, weights=weights)
        evaluation = evaluate(
            [q for q in questions if q.split == arguments.split],
            Corpus.load(connection),
            service,
            list(Mode),
        )
    context = Context(
        split=arguments.split,
        data_date=service.data_date,
        input_hash=input_hash,
        embedding_model=embedder.model,
        embedding_version=embedder.version(),
        weights=f"RRF {weights.rrf:g}, mong muốn {weights.preference:g}",
    )
    path = arguments.directory / "reports" / f"{arguments.split}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(evaluation, context), encoding="utf-8", newline="\n")
    print(f"Đã ghi {path}")


def _judge(arguments: argparse.Namespace, settings: Settings) -> None:
    questions = judging.judged_questions(load_questions(arguments.directory / "queries.json"))
    with (
        psycopg.connect(settings.postgres_dsn, autocommit=True) as connection,
        open_graph(settings) as driver,
    ):
        service = open_service(connection, Embedder(settings), settings.data_dir, driver)
        if arguments.action == "sheet":
            path = settings.data_dir / "build" / "judging.jsonl"
            count = judging.write_sheet(path, connection, service, questions)
            print(f"Đã ghi {count} cặp cần chấm vào {path}")
            return
        ranked = judging.ranked_ids(service, questions)
    judgments = judging.read_judgments(arguments.directory / "judgments.csv")
    results = judging.scores(ranked, judgments)
    path = arguments.directory / "reports" / "judgments.md"
    path.write_text(judging.render(questions, results, judgments), encoding="utf-8", newline="\n")
    print(f"Đã ghi {path}")


def _serve(arguments: argparse.Namespace, settings: Settings) -> None:
    uvicorn.run(create_app(), host=arguments.host, port=arguments.port)


def _openapi(arguments: argparse.Namespace, settings: Settings) -> None:
    contract = json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True)
    arguments.path.write_text(contract + "\n", encoding="utf-8", newline="\n")
    print(f"Đã ghi {arguments.path}")


def _chat(arguments: argparse.Namespace, settings: Settings) -> None:
    key = settings.llm_api_key.get_secret_value()
    if not key.strip():
        raise LlmError("llm_key_required", "Cần đặt LLM_API_KEY trong .env để thử chat.")
    credentials = Credentials.create(settings.llm_provider, key, settings.llm_model)
    with (
        psycopg.connect(settings.postgres_dsn, autocommit=True) as connection,
        open_graph(settings) as driver,
        LlmClient(credentials) as llm,
    ):
        service = open_service(connection, Embedder(settings), settings.data_dir, driver)
        if arguments.check:
            scenarios = load_scenarios(arguments.directory / "conversations.json")
            outcomes = run_scenarios(service, llm, scenarios)
            path = arguments.directory / "reports" / "chat.md"
            label = PROVIDERS[credentials.provider].label
            text = render_conversations(outcomes, label, credentials.model)
            path.write_text(text, encoding="utf-8", newline="\n")
            failed = sum(bool(o.problems) for o in outcomes)
            print(f"Đã ghi {path}: {len(outcomes) - failed}/{len(outcomes)} lượt đạt")
            if failed:
                sys.exit(1)
            return
        _converse(service, llm, arguments.question)


def _converse(service: SearchService, llm: LlmClient, question: str | None) -> None:
    history: list[Message] = []
    displayed: list[int] = []
    text = question or _ask()
    while text:
        history.append(Message("user", text))
        answer = ""
        for event in reply(service, llm, history, displayed):
            match event:
                case Searching(query):
                    print(f"[{f'tìm: {query}' if query else 'đọc chi tiết tin'}]")
                case Found(response):
                    displayed = [r.listing.id for r in response.results]
                case Text(part):
                    answer += part
                    print(part, end="", flush=True)
                case Done(_, dropped):
                    history.append(Message("assistant", answer))
                    print(f"\n[đã loại {len(dropped)} mã không có thật]" if dropped else "")
                case Failed(_, message):
                    history.pop()
                    print(f"\nLỗi: {message}")
        text = None if question else _ask()


def _ask() -> str | None:
    """Câu hỏi tiếp theo; dòng trống hoặc Ctrl+Z, Ctrl+D để thoát."""
    try:
        return input("\nBạn: ").strip()
    except EOFError:
        return None


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    arguments = _parser().parse_args()
    try:
        arguments.run(arguments, get_settings())
    except (PipelineError, EmbeddingError, EvaluationError, LlmError) as error:
        sys.exit(f"Lỗi: {error}")
    except (neo4j.exceptions.DriverError, neo4j.exceptions.Neo4jError) as error:
        sys.exit(f"Lỗi: Neo4j ({error})")
    except psycopg.OperationalError as error:
        sys.exit(f"Lỗi: không kết nối được PostgreSQL ({error})")


if __name__ == "__main__":
    main()
