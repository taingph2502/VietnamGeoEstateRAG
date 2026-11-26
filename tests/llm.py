"""LLM giả: trả lần lượt các luồng SSE soạn sẵn và nhớ những gì đã nhận."""

import json

import httpx


def text(*parts, finish="stop"):
    chunks = [{"choices": [{"delta": {"content": part}}]} for part in parts]
    return [*chunks, {"choices": [{"delta": {}, "finish_reason": finish}]}]


def call(name, arguments, number=0, **extra):
    """Một lời gọi công cụ, tham số bị cắt đôi như khi chảy qua mạng."""
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments, ensure_ascii=False)
    half = len(raw) // 2
    first = {"index": number, "id": f"c{number}", "type": "function", **extra}
    first["function"] = {"name": name, "arguments": raw[:half]}
    rest = {"index": number, "function": {"arguments": raw[half:]}}
    return [
        {"choices": [{"delta": {"tool_calls": [first]}}]},
        {"choices": [{"delta": {"tool_calls": [rest]}}]},
        {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
    ]


class FakeLlm(httpx.BaseTransport):
    """`script` gồm các luồng (danh sách mảnh), hoặc cặp (mã lỗi HTTP, nội dung)."""

    def __init__(self, *script):
        self._script = list(script)
        self.requests: list[httpx.Request] = []

    @property
    def bodies(self):
        return [json.loads(request.content) for request in self.requests]

    def handle_request(self, request):
        self.requests.append(request)
        step = self._script.pop(0)
        if isinstance(step, tuple):
            return httpx.Response(step[0], text=step[1])
        lines = [f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n" for chunk in step]
        return httpx.Response(200, text=": ping\n\n" + "".join(lines) + "data: [DONE]\n\n")
