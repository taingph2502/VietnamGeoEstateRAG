import logging

import httpx
import pytest

from geoestate.chat.provider import PROVIDERS, Credentials, LlmClient, LlmError, Turn
from geoestate.chat.tools import TOOLS
from tests.llm import FakeLlm, call, text

KEY = "sk-bi-mat-123"
QUESTION = [{"role": "user", "content": "chào"}]


def client(fake, provider="gemini", model=""):
    return LlmClient(Credentials.create(provider, KEY, model), fake)


def test_text_is_streamed_then_summed_up():
    *parts, turn = client(FakeLlm(text("Xin ", "chào"))).stream(QUESTION, TOOLS)
    assert parts == ["Xin ", "chào"]
    assert turn == Turn({"role": "assistant", "content": "Xin chào"}, [])


def test_tool_calls_are_joined_and_unknown_fields_are_kept():
    signature = {"google": {"thought_signature": "abc"}}
    fake = FakeLlm(call("search_listings", {"query": "nhà Quận 7"}, extra_content=signature))
    [turn] = client(fake).stream(QUESTION, TOOLS)
    [found] = turn.calls
    assert (found.id, found.name) == ("c0", "search_listings")
    assert found.arguments == '{"query": "nhà Quận 7"}'
    assert turn.message["tool_calls"][0]["extra_content"] == signature
    assert "index" not in turn.message["tool_calls"][0]


@pytest.mark.parametrize("provider", list(PROVIDERS))
def test_request_goes_to_the_provider_with_its_own_options(provider):
    fake = FakeLlm(text("ok"))
    list(client(fake, provider).stream(QUESTION, TOOLS, use_tools=False))
    [request], [body] = fake.requests, fake.bodies
    assert str(request.url) == f"{PROVIDERS[provider].base_url}/chat/completions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert body["model"] == PROVIDERS[provider].default_model
    assert body["tool_choice"] == "none"
    assert body.get("reasoning_effort") == ("none" if provider == "openai" else None)


@pytest.mark.parametrize(
    ("status", "body", "code"),
    [
        (401, f"Incorrect API key provided: {KEY}", "llm_key_invalid"),
        (400, "API_KEY_INVALID", "llm_key_invalid"),
        (400, "tools are not supported", "llm_rejected"),
        (402, "", "llm_quota"),
        (404, "", "llm_model_invalid"),
        (429, "", "llm_quota"),
        (503, "", "llm_unavailable"),
    ],
)
def test_errors_are_explained_without_leaking_the_key(status, body, code, caplog):
    caplog.set_level(logging.DEBUG)
    with pytest.raises(LlmError) as raised:
        list(client(FakeLlm((status, body))).stream(QUESTION, TOOLS))
    assert raised.value.code == code
    assert KEY not in raised.value.message
    assert KEY not in caplog.text


def test_broken_streams_are_errors():
    unfinished = text("đang nói")[:1]
    failed = [{"error": {"message": "hỏng"}}]
    for script in (unfinished, failed):
        with pytest.raises(LlmError) as raised:
            list(client(FakeLlm(script)).stream(QUESTION, TOOLS))
        assert raised.value.code == "llm_unavailable"

    def refuse(request):
        raise httpx.ConnectError("tắt", request=request)

    with pytest.raises(LlmError) as raised:
        list(client(httpx.MockTransport(refuse)).stream(QUESTION, TOOLS))
    assert raised.value.code == "llm_unavailable"


@pytest.mark.parametrize(
    ("provider", "key", "code"),
    [
        ("gemini", "  ", "llm_key_required"),
        ("http://la.vn", KEY, "llm_provider_invalid"),
        ("gemini", "có dấu", "llm_key_invalid"),
        ("gemini", "a\nb", "llm_key_invalid"),
        ("gemini", "a" * 600, "llm_key_invalid"),
    ],
)
def test_bad_credentials_are_refused(provider, key, code):
    with pytest.raises(LlmError) as raised:
        Credentials.create(provider, key)
    assert raised.value.code == code


def test_key_is_hidden():
    assert KEY not in repr(Credentials.create("openai", KEY))
