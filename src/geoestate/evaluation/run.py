"""Chạy bộ câu hỏi qua từng chế độ tìm kiếm."""

import hashlib
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass

from geoestate.evaluation.labels import Corpus, grade, satisfies
from geoestate.evaluation.metrics import CUTOFF, ndcg, reciprocal_rank
from geoestate.evaluation.parsing import describe, expected, understood
from geoestate.evaluation.questions import EvaluationError, Question
from geoestate.search.service import Mode, SearchService


@dataclass(frozen=True)
class Outcome:
    """Kết quả một câu hỏi ở một chế độ. `ndcg`, `mrr` là None khi câu hỏi không có tin đúng."""

    question: Question
    listing_ids: tuple[int, ...]
    satisfied: float | None
    ndcg: float | None
    mrr: float | None
    milliseconds: float


@dataclass(frozen=True)
class ParsingError:
    question: Question
    missing: str
    unexpected: str


@dataclass(frozen=True)
class Evaluation:
    outcomes: dict[Mode, list[Outcome]]
    parsing_errors: list[ParsingError]
    label_hash: str
    without_answer: tuple[str, ...]


def evaluate(
    questions: Sequence[Question],
    corpus: Corpus,
    service: SearchService,
    modes: Sequence[Mode],
) -> Evaluation:
    """Chốt nhãn trước, sau đó mới tìm kiếm.

    Raises:
        EvaluationError: Một thành phần của chế độ đang đo không hoạt động.
    """
    labels = {q.id: grade(q, corpus) for q in questions}
    label_hash = hashlib.sha256(json.dumps(labels, sort_keys=True).encode()).hexdigest()

    # Lượt đầu phải chờ Ollama nạp model và PostgreSQL đọc dữ liệu vào bộ nhớ.
    for mode in modes:
        _search(service, questions[0].query, mode)
    outcomes = {
        mode: [_measure(q, labels[q.id], corpus, service, mode) for q in questions]
        for mode in modes
    }

    errors = []
    for question in questions:
        wanted = expected(question, corpus)
        got = understood(service.understand(question.query).conditions, corpus)
        if wanted != got:
            errors.append(ParsingError(question, describe(wanted - got), describe(got - wanted)))
    without_answer = tuple(q.id for q in questions if not labels[q.id])
    return Evaluation(outcomes, errors, label_hash, without_answer)


def _search(service: SearchService, query: str, mode: Mode):
    response = service.search(query, limit=CUTOFF, mode=mode)
    if response.degraded:
        raise EvaluationError(
            f"Không đo được chế độ {mode}: {', '.join(response.degraded)} không hoạt động"
        )
    return response


def _measure(question, labels, corpus, service, mode) -> Outcome:
    started = time.perf_counter()
    response = _search(service, question.query, mode)
    milliseconds = (time.perf_counter() - started) * 1000
    ids = tuple(result.listing.id for result in response.results)
    good = [satisfies(corpus.listings[i], question, corpus) for i in ids]
    return Outcome(
        question,
        ids,
        sum(good) / len(good) if good else None,
        ndcg(ids, labels) if labels else None,
        reciprocal_rank(ids, labels) if labels else None,
        milliseconds,
    )
