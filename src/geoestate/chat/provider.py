"""Gọi LLM qua giao thức Chat Completions của OpenAI, trả lời dạng luồng.

Khóa chỉ sống trong một yêu cầu. Không ghi khóa hay nội dung phản hồi lỗi vào log hoặc thông báo, vì
vài nhà cung cấp chép lại một phần khóa trong lỗi.
"""

import json
import logging
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field

import httpx
from pydantic import SecretStr

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Provider:
    """`options` là tham số riêng mà nhà cung cấp cần để gọi được công cụ."""

    label: str
    base_url: str
    default_model: str
    key_url: str
    options: Mapping[str, object] = field(default_factory=dict)


# Model mặc định ưu tiên loại rẻ, vì người dùng trả tiền bằng khóa của họ; xem tài liệu từng nhà
# cung cấp ngày 26/12/2026. Danh sách cố định, không nhận URL tùy ý, để server không bị dùng làm
# trung gian gửi yêu cầu tới nơi khác.
PROVIDERS = {
    "gemini": Provider(
        "Google Gemini",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-3.5-flash-lite",
        "https://aistudio.google.com/apikey",
    ),
    "openai": Provider(
        "OpenAI",
        "https://api.openai.com/v1",
        "gpt-6-luna",
        "https://platform.openai.com/api-keys",
        # Chat Completions chỉ cho gọi công cụ khi tắt suy luận.
        {"reasoning_effort": "none"},
    ),
    "groq": Provider(
        "Groq",
        "https://api.groq.com/openai/v1",
        "openai/gpt-oss-120b",
        "https://console.groq.com/keys",
    ),
    "openrouter": Provider(
        "OpenRouter",
        "https://openrouter.ai/api/v1",
        "openai/gpt-6-luna",
        "https://openrouter.ai/keys",
    ),
    "xai": Provider(
        "xAI",
        "https://api.x.ai/v1",
        "grok-4.7",
        "https://console.x.ai",
    ),
}

_MAX_KEY = 512
_MAX_MODEL = 128


class LlmError(Exception):
    """Lỗi báo được cho người dùng. `code` cố định để giao diện xử lý."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Credentials:
    provider: str
    model: str
    key: SecretStr

    @classmethod
    def create(cls, provider: str, key: str, model: str = "") -> "Credentials":
        """Kiểm tra dữ liệu người dùng gửi; `model` trống thì dùng model mặc định.

        Raises:
            LlmError: Thiếu khóa, khóa sai dạng, hoặc nhà cung cấp ngoài danh sách.
        """
        provider, key, model = provider.strip().lower(), key.strip(), model.strip()
        if not key:
            raise LlmError("llm_key_required", "Cần nhập khóa AI để dùng tư vấn.")
        if provider not in PROVIDERS:
            raise LlmError("llm_provider_invalid", "Nhà cung cấp AI không được hỗ trợ.")
        if len(key) > _MAX_KEY or not key.isascii() or not key.isprintable() or " " in key:
            raise LlmError("llm_key_invalid", "Khóa AI không đúng định dạng.")
        if len(model) > _MAX_MODEL or not model.isprintable():
            raise LlmError("llm_model_invalid", "Tên model không hợp lệ.")
        return cls(provider, model or PROVIDERS[provider].default_model, SecretStr(key))


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass
class Turn:
    """Một lượt trả lời đã đọc hết. `message` gửi lại nguyên vẹn trong lượt sau."""

    message: dict
    calls: list[ToolCall]
    is_cut: bool = False


def _error(status: int, body: str) -> LlmError:
    # Gemini trả 400 thay vì 401 khi khóa sai.
    if status in (401, 403) or (status == 400 and "api key" in body.lower().replace("_", " ")):
        return LlmError(
            "llm_key_invalid", "Khóa AI không hợp lệ hoặc không có quyền dùng model này."
        )
    if status == 402:
        return LlmError("llm_quota", "Tài khoản AI đã hết số dư.")
    if status == 404:
        return LlmError("llm_model_invalid", "Nhà cung cấp không có model này, hãy kiểm tra tên.")
    if status == 429:
        return LlmError("llm_quota", "Khóa AI đã hết hạn mức hoặc gọi quá nhanh, hãy thử lại sau.")
    if status >= 500:
        return LlmError("llm_unavailable", "Nhà cung cấp AI đang gặp sự cố, hãy thử lại sau.")
    return LlmError(
        "llm_rejected", "Nhà cung cấp AI từ chối yêu cầu. Model có thể không hỗ trợ gọi công cụ."
    )


def _merge(target: dict, delta: Mapping) -> None:
    """Ghép một mảnh vào lời gọi công cụ.

    Chuỗi `arguments` tới từng đoạn. Trường lạ được giữ nguyên, vì Gemini bắt buộc gửi lại chữ ký
    suy luận nằm trong `extra_content`.
    """
    for name, value in delta.items():
        if name == "function":
            function = target.setdefault("function", {"name": "", "arguments": ""})
            function["name"] = value.get("name") or function["name"]
            function["arguments"] += value.get("arguments") or ""
        elif name != "index" and value is not None:
            target[name] = value


class LlmClient:
    def __init__(self, credentials: Credentials, transport: httpx.BaseTransport | None = None):
        """`transport` chỉ để test thay mạng thật."""
        self._provider = PROVIDERS[credentials.provider]
        self._model = credentials.model
        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {credentials.key.get_secret_value()}"},
            timeout=httpx.Timeout(60, connect=10),
            transport=transport,
        )

    def __enter__(self) -> "LlmClient":
        return self

    def __exit__(self, *_) -> None:
        self._client.close()

    def stream(
        self, messages: Sequence[dict], tools: Sequence[dict], use_tools: bool = True
    ) -> Iterator[str | Turn]:
        """Từng đoạn chữ khi model viết ra, cuối cùng là một `Turn`.

        Raises:
            LlmError: Nhà cung cấp từ chối, không kết nối được hoặc ngắt giữa chừng.
        """
        text, calls, details = "", {}, []
        finish = None
        for chunk in self._chunks(messages, tools, use_tools):
            if chunk.get("error"):
                raise LlmError("llm_unavailable", "Nhà cung cấp AI báo lỗi khi đang trả lời.")
            for choice in (chunk.get("choices") or [])[:1]:
                finish = choice.get("finish_reason") or finish
                delta = choice.get("delta") or {}
                if content := delta.get("content"):
                    text += content
                    yield content
                details += delta.get("reasoning_details") or []
                for position, part in enumerate(delta.get("tool_calls") or []):
                    _merge(calls.setdefault(part.get("index", position), {}), part)
        if finish is None:
            raise LlmError("llm_unavailable", "Kết nối tới nhà cung cấp AI bị ngắt giữa chừng.")

        message: dict = {"role": "assistant", "content": text or None}
        ordered = [calls[index] for index in sorted(calls)]
        for number, call in enumerate(ordered):
            call.setdefault("type", "function")
            call["id"] = call.get("id") or f"call_{number}"
            call.setdefault("function", {"name": "", "arguments": ""})
        if ordered:
            message["tool_calls"] = ordered
        if details:
            message["reasoning_details"] = details
        yield Turn(
            message,
            [ToolCall(c["id"], c["function"]["name"], c["function"]["arguments"]) for c in ordered],
            is_cut=finish == "length",
        )

    def check(self, tools: Sequence[dict]) -> None:
        """Gọi thử với cùng tham số như chat: khóa, model và khả năng gọi công cụ đều phải đúng."""
        for _ in self._chunks(
            [{"role": "user", "content": "Trả lời đúng một từ: OK"}], tools, True
        ):
            return
        raise LlmError("llm_unavailable", "Nhà cung cấp AI không trả lời.")

    def _chunks(self, messages, tools, use_tools) -> Iterator[dict]:
        body = {
            "model": self._model,
            "messages": list(messages),
            "tools": list(tools),
            "tool_choice": "auto" if use_tools else "none",
            "stream": True,
            **self._provider.options,
        }
        try:
            with self._client.stream(
                "POST", f"{self._provider.base_url}/chat/completions", json=body
            ) as response:
                if not response.is_success:
                    response.read()
                    logger.warning("%s trả lỗi %s", self._provider.label, response.status_code)
                    raise _error(response.status_code, response.text)
                for line in response.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line.removeprefix("data:").strip()
                    if data == "[DONE]":
                        return
                    yield json.loads(data)
        except httpx.HTTPError as error:
            logger.warning("Không gọi được %s: %s", self._provider.label, type(error).__name__)
            raise LlmError("llm_unavailable", "Không kết nối được tới nhà cung cấp AI.") from None
        except ValueError:
            raise LlmError(
                "llm_unavailable", "Nhà cung cấp AI trả dữ liệu không đọc được."
            ) from None
