"""Chấm bổ sung: xuất bảng chấm đã giấu tên chế độ, rồi tính điểm từ `judgments.csv`.

Tiêu chí chấm nằm trong `evaluation/judging.md`.
"""

import csv
import json
import random
from collections.abc import Mapping, Sequence
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from geoestate.evaluation.metrics import CUTOFF, bootstrap_difference, ndcg
from geoestate.evaluation.questions import EvaluationError, Question
from geoestate.search.service import Mode, SearchService

SEMANTIC_GROUP = "semantic_intent"
RELATION_GROUP = "relation"
_RELATION_COUNT = 14
_EXCERPT = 420


def judged_questions(questions: Sequence[Question]) -> list[Question]:
    """Mọi câu ngữ nghĩa, và các câu quan hệ lấy từ tập kiểm tra trước."""
    semantic = [q for q in questions if q.group == SEMANTIC_GROUP]
    relation = [q for q in questions if q.group == RELATION_GROUP]
    relation.sort(key=lambda q: (q.split != "test", q.id))
    return semantic + sorted(relation[:_RELATION_COUNT], key=lambda q: q.id)


def ranked_ids(
    service: SearchService, questions: Sequence[Question]
) -> dict[Mode, dict[str, list[int]]]:
    """Mã tin của 10 kết quả đầu, theo chế độ và câu hỏi."""
    ranked: dict[Mode, dict[str, list[int]]] = {mode: {} for mode in Mode}
    for mode in Mode:
        for question in questions:
            response = service.search(question.query, limit=CUTOFF, mode=mode)
            if response.degraded:
                raise EvaluationError(f"{', '.join(response.degraded)} không hoạt động")
            ranked[mode][question.id] = [r.listing.id for r in response.results]
    return ranked


def write_sheet(
    path: Path,
    connection: psycopg.Connection,
    service: SearchService,
    questions: Sequence[Question],
) -> int:
    """Ghi các tin cần chấm, xáo thứ tự. File chứa nội dung tin nên phải nằm ngoài Git."""
    ranked = ranked_ids(service, questions)
    generator = random.Random(0)
    total = 0
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for question in questions:
            pool = sorted({i for mode in Mode for i in ranked[mode][question.id]})
            generator.shuffle(pool)
            with connection.cursor(row_factory=dict_row) as cursor:
                rows = cursor.execute(
                    """
                    SELECT id, title, property_type, price_billion::float8 AS price,
                           area_m2::float8 AS area, bedrooms, legal_status, furnishing, address,
                           regexp_replace(left(description, %s), '\\s+', ' ', 'g') AS excerpt
                    FROM listings WHERE id = ANY(%s)
                    """,
                    (_EXCERPT, pool),
                ).fetchall()
            by_id = {row["id"]: row for row in rows}
            sheet = {
                "question": question.id,
                "query": question.query,
                "listings": [by_id[i] for i in pool],
            }
            file.write(json.dumps(sheet, ensure_ascii=False) + "\n")
            total += len(pool)
    return total


def read_judgments(path: Path) -> dict[str, dict[int, int]]:
    judgments: dict[str, dict[int, int]] = {}
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            score = int(row["score"])
            if score not in (0, 1, 2):
                raise EvaluationError(f"Điểm không hợp lệ: {row}")
            judgments.setdefault(row["question_id"], {})[int(row["listing_id"])] = score
    return judgments


def scores(
    ranked: Mapping[Mode, Mapping[str, Sequence[int]]],
    judgments: Mapping[str, Mapping[int, int]],
) -> dict[Mode, dict[str, tuple[float, float]]]:
    """(nDCG@10, điểm trung bình @10) của từng câu; thứ tự tốt nhất tính trong các tin đã chấm.

    Raises:
        EvaluationError: Có tin trả về chưa được chấm, tức là tìm kiếm đã đổi sau khi chấm.
    """
    result: dict[Mode, dict[str, tuple[float, float]]] = {}
    for mode, by_question in ranked.items():
        result[mode] = {}
        for question_id, ids in by_question.items():
            grades = judgments.get(question_id, {})
            if missing := [i for i in ids if i not in grades]:
                raise EvaluationError(f"{question_id} có tin chưa chấm: {missing}")
            quality = ndcg(ids, grades) if any(grades.values()) else 0.0
            mean = sum(grades[i] for i in ids) / len(ids) if ids else 0.0
            result[mode][question_id] = (quality, mean)
    return result


def render(
    questions: Sequence[Question],
    results: Mapping[Mode, Mapping[str, tuple[float, float]]],
    judgments: Mapping[str, Mapping[int, int]],
) -> str:
    def show(value: float) -> str:
        return f"{value:.3f}".replace(".", ",")

    pairs = sum(len(judgments[q.id]) for q in questions)
    lines = [
        "# Chấm bổ sung bởi Claude",
        "",
        f"{len(questions)} câu hỏi, {pairs} cặp câu hỏi và tin, thang 0/1/2 theo "
        "[tiêu chí](../judging.md). **Người chấm là Claude, cũng là bên xây hệ thống, nên điểm có "
        "thể thiên lệch.** Bảng này không thay luật giữ Neo4j dựa trên nhãn tự động.",
        "",
        "Bảng chấm giấu tên chế độ và xáo thứ tự tin, nhưng việc chấm không mù hoàn toàn: trong "
        "lúc phát triển, người chấm đã thấy một số kết quả của `hybrid_graph` cho vài câu quan hệ.",
    ]
    for group, name in ((SEMANTIC_GROUP, "Câu ngữ nghĩa"), (RELATION_GROUP, "Câu quan hệ")):
        ids = [q.id for q in questions if q.group == group]
        lines += [
            "",
            f"## {name} ({len(ids)} câu)",
            "",
            "| Chế độ | nDCG@10 | Điểm trung bình @10 |",
            "|---|---:|---:|",
        ]
        for mode, by_question in results.items():
            quality, mean = (sum(by_question[i][k] for i in ids) / len(ids) for k in (0, 1))
            lines.append(f"| `{mode}` | {show(quality)} | {show(mean)} |")
        lines += [
            "",
            "| So sánh nDCG@10 | Chênh trung bình | Khoảng tin cậy 95% |",
            "|---|---:|---:|",
        ]
        for new, old in (
            (Mode.HYBRID, Mode.TEXT),
            (Mode.HYBRID, Mode.VECTOR),
            (Mode.HYBRID_GRAPH, Mode.HYBRID),
        ):
            mean, low, high = bootstrap_difference(
                [results[new][i][0] for i in ids], [results[old][i][0] for i in ids]
            )
            lines.append(f"| `{new}` − `{old}` | {show(mean)} | {show(low)} đến {show(high)} |")
    return "\n".join(lines) + "\n"
