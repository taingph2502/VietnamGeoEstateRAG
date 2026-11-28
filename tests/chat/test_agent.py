"""Kịch bản hội thoại với LLM giả, trên dữ liệu mẫu trong PostgreSQL."""

import json

import psycopg
import pytest

from geoestate.chat.agent import MAX_TURNS, Done, Failed, Found, Message, Searching, Text, reply
from geoestate.chat.provider import Credentials, LlmClient
from geoestate.domain.places import PlaceDirectory
from geoestate.evaluation.conversations import load_scenarios, render, run_scenarios
from geoestate.pipeline.load import load
from geoestate.search.service import SearchService
from tests.llm import FakeLlm, call, text

SEARCH = call("search_listings", {"query": "căn hộ Quận 7 có hồ bơi"})


@pytest.fixture(scope="module")
def loaded(connection, dataset):
    load(connection, dataset)
    return connection


@pytest.fixture
def service(loaded, embedder, reference):
    return SearchService(loaded, embedder, PlaceDirectory.load(reference / "hcmc_wards.json"))


def client(fake):
    return LlmClient(Credentials.create("gemini", "khoa"), fake)


def ask(service, fake, *messages, displayed=()):
    roles = ["user", "assistant"]
    history = [Message(roles[i % 2], m) for i, m in enumerate(messages or ["Tìm căn hộ"])]
    return list(reply(service, client(fake), history, displayed))


def answer(events):
    return "".join(e.text for e in events if isinstance(e, Text))


def test_general_question_needs_no_tool(service):
    fake = FakeLlm(text("Chào bạn, ", "tôi giúp được gì?"))
    events = ask(service, fake, "Chào")
    assert answer(events) == "Chào bạn, tôi giúp được gì?"
    assert events[-1] == Done((), ())
    assert len(fake.requests) == 1


def test_search_then_answer_with_real_listings(service):
    fake = FakeLlm(SEARCH, text("Nên xem [tin:90000001] và [tin:12345678]."))
    events = ask(service, fake)
    assert events[0] == Searching("căn hộ Quận 7 có hồ bơi")
    shown = [r.listing.id for e in events if isinstance(e, Found) for r in e.response.results]
    assert 90000001 in shown
    assert answer(events) == "Nên xem [tin:90000001] và ."
    assert events[-1] == Done((90000001,), (12345678,))

    system, _, called, result = fake.bodies[1]["messages"]
    assert "04/10/2026" in system["content"]
    assert called["tool_calls"][0]["id"] == result["tool_call_id"]
    seen = [listing["id"] for listing in json.loads(result["content"])["tin"]]
    assert seen == shown


def test_listing_outside_tool_results_cannot_be_cited(service):
    events = ask(service, FakeLlm(text("Xem [tin:90000001]")))
    assert events[-1] == Done((), (90000001,))


def test_displayed_listings_are_known_and_marked_as_data(service):
    fake = FakeLlm(call("get_listings", {"ids": ["90000001", 1]}), text("[tin:90000001] rẻ hơn"))
    events = ask(service, fake, "So sánh hai tin", displayed=[90000001, 90000002, 5])
    assert events[0] == Searching(None)
    assert events[-1] == Done((90000001,), ())
    question = fake.bodies[0]["messages"][-1]["content"]
    assert question.startswith("<tin_dang_hien_thi>")
    assert question.endswith("So sánh hai tin")
    result = json.loads(fake.bodies[1]["messages"][-1]["content"])
    assert result["ma_khong_ton_tai"] == [1]
    assert result["tin"][0]["mo_ta"]


def test_unknown_id_from_the_user_is_repeated_as_plain_text(service):
    fake = FakeLlm(call("get_listings", {"ids": [99999999]}), text("Không có tin 99999999."))
    events = ask(service, fake, "Xem tin 99999999")
    assert answer(events) == "Không có tin 99999999."
    assert events[-1] == Done((), ())


def test_the_last_turn_must_answer(service):
    fake = FakeLlm(SEARCH, SEARCH, text("Đây là kết quả"))
    events = ask(service, fake)
    assert isinstance(events[-1], Done)
    assert [body["tool_choice"] for body in fake.bodies] == ["auto", "auto", "none"]
    assert len(fake.requests) == MAX_TURNS


def test_no_answer_is_an_error(service):
    events = ask(service, FakeLlm(SEARCH, SEARCH, SEARCH))
    assert events[-1].code == "llm_empty"


@pytest.mark.parametrize(
    "bad",
    [
        call("search_listings", "{hỏng"),
        call("search_listings", {"query": " "}),
        call("get_listings", {"ids": ["abc"]}),
        call("xoa_du_lieu", {}),
    ],
)
def test_bad_tool_calls_are_returned_to_the_model(service, bad):
    fake = FakeLlm(bad, text("Xin lỗi"))
    assert isinstance(ask(service, fake)[-1], Done)
    assert "loi" in json.loads(fake.bodies[1]["messages"][-1]["content"])


def test_results_stay_when_the_model_fails_later(service):
    events = ask(service, FakeLlm(SEARCH, (503, "")))
    assert any(isinstance(e, Found) for e in events)
    assert events[-1].code == "llm_unavailable"


def test_database_failure_is_reported(service, monkeypatch):
    def fail(*_, **__):
        raise psycopg.OperationalError("tắt")

    monkeypatch.setattr(service, "search", fail)
    events = ask(service, FakeLlm(SEARCH))
    assert events[-1] == Failed("search_unavailable", events[-1].message)


def test_rental_search_returns_no_listing(service):
    fake = FakeLlm(call("search_listings", {"query": "thuê căn hộ quận 7"}), text("Chưa hỗ trợ"))
    [found] = [e for e in ask(service, fake) if isinstance(e, Found)]
    assert found.response.results == ()
    assert "chưa hỗ trợ" in fake.bodies[1]["messages"][-1]["content"]


def test_only_recent_history_is_sent_and_starts_with_the_user(service):
    fake = FakeLlm(text("ok"))
    ask(service, fake, *(f"câu {i}" for i in range(21)))
    messages = fake.bodies[0]["messages"]
    assert [m["role"] for m in messages[:2]] == ["system", "user"]
    assert len(messages) <= 13
    assert messages[-1]["content"] == "câu 20"


def test_text_before_a_tool_call_is_a_separate_paragraph(service):
    fake = FakeLlm([*text("Để tôi tìm.")[:1], *SEARCH], text("Có vài tin."))
    assert answer(ask(service, fake)) == "Để tôi tìm.\n\nCó vài tin."


def test_scenario_file_is_valid_and_problems_are_found(service, tmp_path, monkeypatch):
    monkeypatch.setattr("geoestate.evaluation.conversations._QUOTA_WAIT", 0)
    path = tmp_path / "x.json"
    turns = [
        {"user": "a", "searches": True, "cites": True, "conditions": ["Quận 7", "metro"]},
        {"user": "b", "searches": False, "cites": False, "mentions": ["luật sư"]},
        {"user": "c"},
    ]
    path.write_text(json.dumps([{"id": "thu", "turns": turns}]), encoding="utf-8")
    fake = FakeLlm(SEARCH, text("[tin:90000001] [tin:1234]"), text("Hỏi Luật sư"), *[(429, "")] * 2)
    outcomes = run_scenarios(service, client(fake), load_scenarios(path))
    assert [o.problems for o in outcomes] == [
        ("model bịa 1 mã tin (đã bị loại)", "thiếu điều kiện metro"),
        (),
        ("lỗi llm_quota",),
    ]
    assert "Đạt 1/3 lượt" in render(outcomes, "Gemini", "m")


def test_real_scenarios_load(sample_dir):
    scenarios = load_scenarios(sample_dir.parents[1] / "evaluation" / "conversations.json")
    assert len(scenarios) >= 8
