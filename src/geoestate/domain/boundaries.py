"""Ranh giới phường: điểm nằm trong phường nào, cách phường bao xa."""

import json
import math
from pathlib import Path

Point = tuple[float, float]  # (vĩ độ, kinh độ)

_METRES_PER_DEGREE = 111_195.0
# Ranh giới trong dữ liệu đã được làm gọn nên có khe hở nhỏ giữa các phường.
TOLERANCE_M = 100.0


def distance_km(a: Point, b: Point) -> float:
    """Khoảng cách đường chim bay (công thức haversine)."""
    lat_a, lon_a, lat_b, lon_b = map(math.radians, (*a, *b))
    h = (
        math.sin((lat_b - lat_a) / 2) ** 2
        + math.cos(lat_a) * math.cos(lat_b) * math.sin((lon_b - lon_a) / 2) ** 2
    )
    return 2 * 6371.0 * math.asin(math.sqrt(h))


class WardBoundaries:
    """Ranh giới các phường, theo mã phường."""

    def __init__(self, polygons: dict[str, list]):
        """`polygons[mã]` là danh sách đa giác; mỗi đa giác gồm vòng ngoài rồi các lỗ, mỗi vòng
        là các điểm `[kinh độ, vĩ độ]` khép kín (giống GeoJSON)."""
        self._polygons = polygons
        self._boxes = {}
        for ward_id, parts in polygons.items():
            lons = [p[0] for part in parts for p in part[0]]
            lats = [p[1] for part in parts for p in part[0]]
            self._boxes[ward_id] = (min(lats), min(lons), max(lats), max(lons))

    @classmethod
    def load(cls, path: Path) -> "WardBoundaries":
        """Đọc từ `data/reference/hcmc_boundaries.json`."""
        return cls(json.loads(path.read_text(encoding="utf-8"))["wards"])

    def ward_at(self, point: Point) -> str | None:
        """Mã phường chứa điểm, hoặc phường gần nhất trong sai số ranh giới."""
        margin = 2 * TOLERANCE_M / _METRES_PER_DEGREE
        near = [
            (self.distance_m(ward_id, point), ward_id)
            for ward_id, (south, west, north, east) in self._boxes.items()
            if south - margin <= point[0] <= north + margin
            and west - margin <= point[1] <= east + margin
        ]
        distance, ward_id = min(near, default=(math.inf, None))
        return ward_id if distance <= TOLERANCE_M else None

    def distance_m(self, ward_id: str, point: Point) -> float:
        """Khoảng cách từ điểm tới phường, bằng 0 khi nằm trong."""
        # Đưa về mặt phẳng quanh điểm: đủ chính xác ở quy mô thành phố.
        lat, lon = point
        scale = _METRES_PER_DEGREE * math.cos(math.radians(lat))
        nearest = math.inf
        inside = False
        for part in self._polygons[ward_id]:
            for ring in part:
                xy = [((x - lon) * scale, (y - lat) * _METRES_PER_DEGREE) for x, y in ring]
                for (x1, y1), (x2, y2) in zip(xy, xy[1:], strict=False):
                    # Luật chẵn lẻ xử lý luôn các lỗ và nhiều đa giác rời nhau.
                    if (y1 > 0) != (y2 > 0) and x1 - y1 * (x2 - x1) / (y2 - y1) > 0:
                        inside = not inside
                    dx, dy = x2 - x1, y2 - y1
                    length = dx * dx + dy * dy
                    t = max(0.0, min(1.0, -(x1 * dx + y1 * dy) / length)) if length else 0.0
                    nearest = min(nearest, math.hypot(x1 + t * dx, y1 + t * dy))
        return 0.0 if inside else nearest
