"""Nới điều kiện khi quá ít kết quả."""

from collections.abc import Iterator, Sequence
from dataclasses import replace

from geoestate.domain.places import PlaceDirectory, PlaceKind
from geoestate.search.conditions import Condition, InPlaces, InRange, Near, Strength
from geoestate.search.graph import Linked

_DISTANCE_RATIO = 0.5
_RANGE_RATIO = 0.15


def _widen_distance(condition: Condition, _: PlaceDirectory) -> Condition:
    return (
        condition.widened(_DISTANCE_RATIO) if isinstance(condition, (Near, Linked)) else condition
    )


def _widen_range(condition: Condition, _: PlaceDirectory) -> Condition:
    if isinstance(condition, InRange) and condition.field in ("price_billion", "area_m2"):
        return condition.widened(_RANGE_RATIO)
    return condition


def _widen_places(condition: Condition, directory: PlaceDirectory) -> Condition:
    """Mở sang các phường có chung quận cũ."""
    if not isinstance(condition, InPlaces):
        return condition
    areas = [p for p in directory.places if p.kind is PlaceKind.FORMER_AREA]
    wards = set(condition.ward_ids)
    for area in areas:
        if area.name in condition.former_areas:
            wards.update(area.ward_ids)
    neighbours = {
        ward_id
        for area in areas
        if not wards.isdisjoint(area.ward_ids)
        for ward_id in area.ward_ids
    }
    return replace(condition, ward_ids=tuple(sorted(wards | neighbours)))


_STEPS = (_widen_distance, _widen_range, _widen_places)


def relaxations(
    conditions: Sequence[Condition], directory: PlaceDirectory
) -> Iterator[tuple[Condition, ...]]:
    """Các mức nới, mức sau gồm cả mức trước. Bỏ qua mức không thay đổi gì."""
    current = tuple(conditions)
    for step in _STEPS:
        widened = tuple(
            step(c, directory) if c.strength is Strength.REQUIRED and not c.locked else c
            for c in current
        )
        if widened != current:
            current = widened
            yield current
