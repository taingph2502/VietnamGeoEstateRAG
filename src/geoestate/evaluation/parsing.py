"""So cách hệ thống hiểu câu hỏi với điều kiện đã khai báo."""

from collections.abc import Iterable

from geoestate.evaluation.labels import Corpus, in_places
from geoestate.evaluation.questions import Question
from geoestate.search.conditions import (
    BelongsTo,
    Condition,
    HasFeature,
    InPlaces,
    InRange,
    Near,
    OneOf,
    Strength,
)

_FIELDS = {"price_billion": "price", "area_m2": "area"}


def _place_ids(corpus: Corpus, matches) -> frozenset[int]:
    """Khu vực được so bằng tập tin nằm trong đó, vì một nơi có nhiều cách gọi đúng."""
    return frozenset(i for i, row in corpus.listings.items() if matches(row))


def expected(question: Question, corpus: Corpus) -> set[tuple]:
    items: set[tuple] = set()
    for part, strength in (
        (question.required, "required"),
        (question.excluded, "excluded"),
        (question.preferred, "preferred"),
    ):
        for key, value in part.items():
            if key in ("price", "area", "bedrooms", "bathrooms"):
                items.add((strength, key, *(None if v is None else round(v, 3) for v in value)))
            elif key == "places":
                ids = _place_ids(corpus, lambda row, names=value: in_places(row, names))
                items.add((strength, "places", ids))
            elif key == "near":
                items |= {(strength, "near", category, km) for category, km in value.items()}
            elif key == "features":
                items |= {(strength, "feature", code) for code in value}
            elif key == "price_target":
                items.add((strength, "price_target", value))
            elif key in ("property_type", "legal_status", "furnishing"):
                items.add((strength, key, frozenset(value)))
            elif key == "projects":
                items.add((strength, "projects"))
            # "mentions" không có trong danh mục nên không phải lỗi phân tích.
    return items


def understood(conditions: Iterable[Condition], corpus: Corpus) -> set[tuple]:
    items: set[tuple] = set()
    for condition in conditions:
        strength = condition.strength.value
        match condition:
            case InRange():
                field = _FIELDS.get(condition.field, condition.field)
                bounds = (condition.low, condition.high)
                items.add((strength, field, *(None if v is None else round(v, 3) for v in bounds)))
                if condition.target is not None:
                    items.add((Strength.PREFERRED.value, f"{field}_target", condition.target))
            case OneOf():
                items.add((strength, condition.field, frozenset(condition.codes)))
            case InPlaces():
                ids = _place_ids(
                    corpus,
                    lambda row, c=condition: (
                        row["ward_id"] in c.ward_ids or row["former_area"] in c.former_areas
                    ),
                )
                items.add((strength, "places", ids))
            case Near():
                items.add((strength, "near", condition.category, condition.km))
            case HasFeature():
                items.add((strength, "feature", condition.code))
            # Dự án, đường được hỏi nằm ở `targets`, không phải điều kiện khai báo.
            case BelongsTo() if condition.strength is Strength.EXCLUDED:
                items.add((strength, "projects"))
    return items


def describe(items: Iterable[tuple]) -> str:
    """Dạng ngắn để in ra; tập tin của khu vực chỉ ghi số lượng."""
    parts = []
    for item in items:
        values = [
            f"{len(v)} tin" if isinstance(v, frozenset) and "places" in item else v for v in item
        ]
        parts.append(
            " ".join(",".join(sorted(v)) if isinstance(v, frozenset) else str(v) for v in values)
        )
    return "; ".join(sorted(parts))
