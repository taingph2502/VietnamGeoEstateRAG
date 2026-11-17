"""Gộp thứ hạng các nhánh, cộng điểm mong muốn và đa dạng hóa."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from geoestate.search.conditions import Condition
from geoestate.search.listing import FoundListing


@dataclass(frozen=True)
class Weights:
    """Chỉ chỉnh trên tập phát triển, xem `docs/evaluation.md`.

    Attributes:
        rrf: Hằng số của Reciprocal Rank Fusion.
        preference: Trọng số của điểm mong muốn (0 đến 1) so với điểm gộp thứ hạng (0 đến 1).
    """

    rrf: float = 60
    preference: float = 2.0


MAX_PER_CLUSTER = 3


def fuse(branches: Iterable[Sequence[int]], constant: float) -> dict[int, float]:
    """Reciprocal Rank Fusion, chia để tin đứng đầu mọi nhánh được đúng 1 điểm."""
    branches = [branch for branch in branches if branch]
    scores: dict[int, float] = {}
    for branch in branches:
        for rank, listing_id in enumerate(branch, start=1):
            share = (constant + 1) / (constant + rank) / len(branches)
            scores[listing_id] = scores.get(listing_id, 0.0) + share
    return scores


def preference(listing: FoundListing, conditions: Sequence[Condition]) -> float:
    """Trung bình điểm của các điều kiện có chấm điểm."""
    scores = [s for c in conditions if (s := c.score(listing)) is not None]
    return sum(scores) / len(scores) if scores else 0.0


def order(
    fused: Mapping[int, float],
    listings: Mapping[int, FoundListing],
    conditions: Sequence[Condition],
    weights: Weights,
) -> list[tuple[FoundListing, float]]:
    """Tin kèm điểm, cao trước."""
    scored = [
        (listing, fused[listing_id] + weights.preference * preference(listing, conditions))
        for listing_id, listing in listings.items()
    ]
    return sorted(scored, key=lambda item: (-item[1], item[0].id))


def diversify[T](items: Iterable[tuple[FoundListing, T]]) -> list[tuple[FoundListing, T]]:
    """Giữ tối đa `MAX_PER_CLUSTER` tin mỗi cụm vị trí."""
    seen: Counter[str] = Counter()
    kept = []
    for listing, extra in items:
        if listing.location_cluster is not None:
            seen[listing.location_cluster] += 1
            if seen[listing.location_cluster] > MAX_PER_CLUSTER:
                continue
        kept.append((listing, extra))
    return kept
