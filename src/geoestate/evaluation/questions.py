"""Đọc bộ câu hỏi `evaluation/queries.json`."""

import json
from dataclasses import dataclass, field
from pathlib import Path


class EvaluationError(Exception):
    """Không thể đánh giá đúng: bộ câu hỏi sai hoặc thành phần cần đo đang tắt."""


# Khóa hợp lệ của từng phần, để lỗi gõ sai không âm thầm làm mất một điều kiện.
_KEYS = {
    "required": {"property_type", "price", "area", "bedrooms", "bathrooms", "places"},
    "preferred": {
        "near",
        "features",
        "price_target",
        "mentions",
        "legal_status",
        "furnishing",
    },
    "excluded": {"property_type", "near", "places", "projects"},
}


@dataclass(frozen=True)
class Question:
    id: str
    group: str
    split: str
    query: str
    required: dict
    preferred: dict = field(default_factory=dict)
    excluded: dict = field(default_factory=dict)
    targets: tuple[dict, ...] = ()


def load_questions(path: Path) -> list[Question]:
    questions = []
    for item in json.loads(path.read_text(encoding="utf-8")):
        for part, allowed in _KEYS.items():
            if unknown := item.get(part, {}).keys() - allowed:
                raise EvaluationError(f"{item['id']}: khóa lạ trong {part}: {sorted(unknown)}")
        if item["split"] not in ("dev", "test"):
            raise EvaluationError(f"{item['id']}: split không hợp lệ")
        targets = tuple(item.pop("targets", ()))
        questions.append(Question(**item, targets=targets))
    if len({q.id for q in questions}) != len(questions):
        raise EvaluationError("Trùng mã câu hỏi")
    return questions
