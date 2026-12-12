"""Độ đo xếp hạng và khoảng tin cậy."""

import math
import random
from collections.abc import Mapping, Sequence

CUTOFF = 10


def _dcg(grades: Sequence[int]) -> float:
    return sum((2**g - 1) / math.log2(rank + 1) for rank, g in enumerate(grades, start=1))


def ndcg(ranked: Sequence[int], grades: Mapping[int, int], cutoff: int = CUTOFF) -> float:
    """nDCG so với thứ tự tốt nhất có thể trên toàn bộ dữ liệu, không chỉ trên các tin tìm được."""
    ideal = _dcg(sorted(grades.values(), reverse=True)[:cutoff])
    if not ideal:
        raise ValueError("Câu hỏi không có tin đúng")
    return _dcg([grades.get(i, 0) for i in ranked[:cutoff]]) / ideal


def reciprocal_rank(
    ranked: Sequence[int], grades: Mapping[int, int], cutoff: int = CUTOFF, minimum: int = 2
) -> float:
    """Nghịch đảo thứ hạng của tin đầu tiên đạt từ `minimum` điểm."""
    for rank, listing_id in enumerate(ranked[:cutoff], start=1):
        if grades.get(listing_id, 0) >= minimum:
            return 1 / rank
    return 0.0


def percentile(values: Sequence[float], share: float) -> float:
    """Phân vị theo cách lấy phần tử gần nhất."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def share_interval(right: int, total: int) -> tuple[float, float]:
    """Khoảng tin cậy 95% của một tỷ lệ, theo Wilson."""
    z = 1.96
    share, spread = right / total, z * z / total
    middle = (share + spread / 2) / (1 + spread)
    half = z * math.sqrt(share * (1 - share) / total + spread / (4 * total)) / (1 + spread)
    return max(0.0, middle - half), min(1.0, middle + half)


def bootstrap_difference(
    first: Sequence[float],
    second: Sequence[float],
    samples: int = 10_000,
    seed: int = 0,
    clusters: Sequence[str] | None = None,
) -> tuple[float, float, float]:
    """Mức chênh trung bình `first - second` theo từng câu hỏi và khoảng tin cậy 95%.

    `clusters` là nhóm của từng câu; cả nhóm được lấy mẫu cùng nhau, vì các câu cùng khuôn không
    độc lập và tính riêng từng câu sẽ cho khoảng tin cậy hẹp quá mức.
    """
    differences = [a - b for a, b in zip(first, second, strict=True)]
    generator = random.Random(seed)
    size = len(differences)
    if clusters is None:
        means = sorted(sum(generator.choices(differences, k=size)) / size for _ in range(samples))
    else:
        grouped: dict[str, list[float]] = {}
        for cluster, difference in zip(clusters, differences, strict=True):
            grouped.setdefault(cluster, []).append(difference)
        sums = [(sum(values), len(values)) for values in grouped.values()]
        means = []
        for _ in range(samples):
            drawn = generator.choices(sums, k=len(sums))
            means.append(sum(total for total, _ in drawn) / sum(count for _, count in drawn))
        means.sort()
    return (
        sum(differences) / size,
        means[int(0.025 * samples)],
        means[int(0.975 * samples) - 1],
    )
