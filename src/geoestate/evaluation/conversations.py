"""Bộ kịch bản hội thoại: chạy chat với LLM thật và kiểm tra hành vi, không chấm văn phong."""

import json
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from geoestate.chat.agent import Done, Failed, Found, Message, Text, reply
from geoestate.chat.provider import LlmClient
from geoestate.domain.text import fold
from geoestate.search.service import SearchService

_WORKERS = 3
_QUOTA_WAIT = 60  # Giây; gói miễn phí giới hạn số lần gọi mỗi phút


@dataclass(frozen=True)
class ExpectedTurn:
    """Điều phải đúng sau một câu hỏi. None nghĩa là không kiểm tra.

    Attributes:
        searches: Trợ lý có gọi `search_listings` hay không.
        cites: Câu trả lời có dẫn mã tin hay không.
        conditions: Mỗi cụm phải nằm trong một điều kiện của lần tìm cuối.
        mentions: Câu trả lời phải chứa ít nhất một cụm.
    """

    user: str
    searches: bool | None = None
    cites: bool | None = None
    conditions: tuple[str, ...] = ()
    mentions: tuple[str, ...] = ()


@dataclass(frozen=True)
class Outcome:
    scenario: str
    turn: int
    problems: tuple[str, ...]


def load_scenarios(path: Path) -> dict[str, list[ExpectedTurn]]:
    items = json.loads(path.read_text(encoding="utf-8"))
    return {item["id"]: [ExpectedTurn(**turn) for turn in item["turns"]] for item in items}


def _problems(expected: ExpectedTurn, events: Sequence, answer: str) -> list[str]:
    end = events[-1]
    if isinstance(end, Failed):
        return [f"lỗi {end.code}"]
    problems = []
    searches = [e.response for e in events if isinstance(e, Found)]
    if end.dropped:
        problems.append(f"model bịa {len(end.dropped)} mã tin (đã bị loại)")
    if expected.searches is not None and bool(searches) != expected.searches:
        problems.append("không tìm tin" if expected.searches else "tìm tin khi không cần")
    if expected.cites is not None and bool(end.cited) != expected.cites:
        problems.append("không dẫn mã tin" if expected.cites else "dẫn mã tin khi không nên")
    labels = [fold(c.label) for c in searches[-1].conditions] if searches else []
    for wanted in expected.conditions:
        if not any(fold(wanted) in label for label in labels):
            problems.append(f"thiếu điều kiện {wanted}")
    if expected.mentions and not any(fold(m) in fold(answer) for m in expected.mentions):
        problems.append("thiếu ý bắt buộc")
    return problems


def run_scenarios(
    service: SearchService, llm: LlmClient, scenarios: dict[str, list[ExpectedTurn]]
) -> list[Outcome]:
    """Các kịch bản độc lập nên chạy song song; số luồng ít để không chạm giới hạn tốc độ."""
    with ThreadPoolExecutor(_WORKERS) as pool:
        groups = pool.map(lambda item: _run(service, llm, *item), scenarios.items())
        return [outcome for group in groups for outcome in group]


def _run(
    service: SearchService, llm: LlmClient, name: str, turns: Sequence[ExpectedTurn]
) -> list[Outcome]:
    outcomes = []
    history: list[Message] = []
    displayed: list[int] = []
    for number, expected in enumerate(turns, start=1):
        history.append(Message("user", expected.user))
        events = list(reply(service, llm, history, displayed))
        if isinstance(events[-1], Failed) and events[-1].code == "llm_quota":
            time.sleep(_QUOTA_WAIT)
            events = list(reply(service, llm, history, displayed))
        answer = "".join(e.text for e in events if isinstance(e, Text))
        outcomes.append(Outcome(name, number, tuple(_problems(expected, events, answer))))
        if isinstance(events[-1], Done):
            history.append(Message("assistant", answer))
        else:
            history.pop()
        for event in events:
            if isinstance(event, Found):
                displayed = [r.listing.id for r in event.response.results]
    return outcomes


def render(outcomes: Sequence[Outcome], provider: str, model: str) -> str:
    """Báo cáo Markdown; chỉ có tên kịch bản và kết quả, không có nội dung trả lời."""
    passed = sum(not o.problems for o in outcomes)
    lines = [
        "# Kịch bản hội thoại",
        "",
        f"Model `{model}` qua {provider}. Đạt {passed}/{len(outcomes)} lượt.",
        "",
        "| Kịch bản | Lượt | Kết quả |",
        "|---|---:|---|",
        *(f"| {o.scenario} | {o.turn} | {'; '.join(o.problems) or 'đạt'} |" for o in outcomes),
    ]
    return "\n".join(lines) + "\n"
