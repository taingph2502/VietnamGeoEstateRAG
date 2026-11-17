"""Đối chiếu tin với điều kiện và viết câu giải thích, chỉ từ dữ liệu của tin."""

from collections.abc import Sequence
from dataclasses import dataclass

from geoestate.domain.catalog import PROPERTY_TYPES
from geoestate.search.conditions import (
    Condition,
    InPlaces,
    InRange,
    OneOf,
    Strength,
    lower_first,
    number,
)
from geoestate.search.listing import FoundListing


@dataclass(frozen=True)
class Check:
    """Một điều kiện của câu hỏi và dữ liệu của tin về điều kiện đó."""

    condition: str
    evidence: str


@dataclass(frozen=True)
class Explanation:
    """Kết quả đối chiếu với điều kiện gốc.

    Attributes:
        met: Điều kiện đã đạt.
        relaxed: Điều kiện bắt buộc không đạt, tin chỉ có mặt vì đã nới.
        missed: Điều kiện mong muốn không đạt.
    """

    met: tuple[Check, ...]
    relaxed: tuple[Check, ...]
    missed: tuple[Check, ...]
    text: str


def _summary(listing: FoundListing) -> str:
    facts = [PROPERTY_TYPES[listing.property_type].label]
    facts.append(f"{number(listing.price_billion)} tỷ" if listing.price_billion else "chưa rõ giá")
    if listing.area_m2:
        facts.append(f"{number(listing.area_m2)} m²")
    if listing.bedrooms:
        facts.append(f"{listing.bedrooms} phòng ngủ")
    place = listing.ward or listing.address
    former = f" ({listing.former_area} cũ)" if listing.former_area else ""
    return f"{', '.join(facts)}, ở {place}{former}."


def explain(listing: FoundListing, conditions: Sequence[Condition]) -> Explanation:
    met, relaxed, missed = [], [], []
    extra = []  # Điều đã đạt mà câu tóm tắt chưa nói
    for condition in conditions:
        check = Check(condition.label, condition.evidence(listing))
        if condition.satisfied_by(listing):
            met.append(check)
            if not isinstance(condition, (InRange, InPlaces)) and not (
                isinstance(condition, OneOf) and condition.field == "property_type"
            ):
                extra.append(check.evidence)
        elif condition.strength is Strength.PREFERRED:
            missed.append(check)
        else:
            relaxed.append(check)
    sentences = [_summary(listing)]
    if extra:
        sentences.append(". ".join(extra) + ".")
    if relaxed:
        gaps = "; ".join(f"{lower_first(c.condition)} ({c.evidence})" for c in relaxed)
        sentences.append(f"Chưa đạt: {gaps}.")
    if missed:
        gaps = "; ".join(lower_first(c.evidence) for c in missed)
        sentences.append(f"Lưu ý: {gaps}.")
    return Explanation(tuple(met), tuple(relaxed), tuple(missed), " ".join(sentences))
