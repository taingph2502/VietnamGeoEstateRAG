"""Nhãn tự động, tính thẳng từ dữ liệu tin.

Module này không được gọi `geoestate.search` hay đọc Neo4j: nhãn phải độc lập với thứ đang được đo.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from statistics import median

import psycopg
from psycopg.rows import dict_row

from geoestate.domain.boundaries import Point, distance_km
from geoestate.domain.text import normalize
from geoestate.evaluation.questions import EvaluationError, Question

# Điểm theo khoảng cách chim bay tới địa điểm được hỏi.
_DISTANCE_GRADES = ((1.0, 3), (2.0, 2), (4.0, 1))
MAX_GRADE = 3


@dataclass
class Corpus:
    """Mọi tin tìm kiếm được, cùng dữ liệu cần để gán nhãn."""

    listings: dict[int, dict]
    amenities: dict[tuple[str, str], list[Point]]
    nearest_km: dict[int, dict[str, float]] = field(default_factory=dict)

    @classmethod
    def load(cls, connection: psycopg.Connection) -> "Corpus":
        with connection.cursor(row_factory=dict_row) as cursor:
            rows = cursor.execute(
                """
                SELECT l.id, l.property_type, l.price_billion::float8 AS price,
                       l.area_m2::float8 AS area, l.bedrooms, l.bathrooms, l.features,
                       l.legal_status, l.furnishing, l.latitude, l.longitude, l.ward_id,
                       w.name AS ward, f.name AS former_area, p.name AS project,
                       s.name AS street, l.title || ' ' || l.description AS text
                FROM listings l
                LEFT JOIN wards w ON w.id = l.ward_id
                LEFT JOIN former_areas f ON f.id = l.former_area_id
                LEFT JOIN projects p ON p.id = l.project_id
                LEFT JOIN streets s ON s.id = l.street_id
                WHERE l.duplicate_of IS NULL
                """
            ).fetchall()
        amenities = defaultdict(list)
        for category, name, latitude, longitude in connection.execute(
            "SELECT category, name, latitude, longitude FROM amenities WHERE name IS NOT NULL"
        ):
            amenities[category, name].append((latitude, longitude))
        nearest: dict[int, dict[str, float]] = defaultdict(dict)
        for listing_id, category, km in connection.execute(
            """
            SELECT k.listing_id, a.category, min(coalesce(k.driving_km, k.straight_km))
            FROM listing_amenities k JOIN amenities a ON a.id = k.amenity_id GROUP BY 1, 2
            """
        ):
            nearest[listing_id][category] = km
        return cls({row["id"]: row for row in rows}, dict(amenities), dict(nearest))

    def in_project(self, name: str) -> list[dict]:
        """Tin của dự án, gồm các phân khu có tên dạng "X - <dự án>"."""
        found = [
            row
            for row in self.listings.values()
            if row["project"] and (row["project"] == name or row["project"].endswith(f" - {name}"))
        ]
        if not found:
            raise EvaluationError(f"Không có tin nào thuộc dự án {name}")
        return found


def _in_range(value: float | None, bounds: list) -> bool:
    low, high = bounds
    return value is not None and (low is None or value >= low) and (high is None or value <= high)


def in_places(row: dict, places: list[str]) -> bool:
    return row["ward"] in places or row["former_area"] in places


def _is_near(row: dict, corpus: Corpus, category: str, km: float) -> bool:
    return corpus.nearest_km.get(row["id"], {}).get(category, float("inf")) <= km


def satisfies(row: dict, question: Question, corpus: Corpus) -> bool:
    """Tin đạt mọi điều kiện bắt buộc và không phạm điều kiện loại trừ."""
    required, excluded = question.required, question.excluded
    ranges = ("price", "area", "bedrooms", "bathrooms")
    return (
        row["property_type"] in required.get("property_type", [row["property_type"]])
        and all(_in_range(row[key], required[key]) for key in ranges if key in required)
        and ("places" not in required or in_places(row, required["places"]))
        and row["property_type"] not in excluded.get("property_type", [])
        and not in_places(row, excluded.get("places", []))
        and not (excluded.get("near") and row["latitude"] is None)
        and not any(_is_near(row, corpus, c, km) for c, km in excluded.get("near", {}).items())
        and not any(
            (row["project"] or "").endswith(project) for project in excluded.get("projects", [])
        )
    )


def _preference_grade(row: dict, question: Question, corpus: Corpus) -> int:
    """3 khi đạt mọi mong muốn (hoặc không có), 2 khi đạt ít nhất một nửa, còn lại 1."""
    wanted = question.preferred
    checks = [code in row["features"] for code in wanted.get("features", [])]
    checks += [_is_near(row, corpus, c, km) for c, km in wanted.get("near", {}).items()]
    checks += [row[key] in wanted[key] for key in ("legal_status", "furnishing") if key in wanted]
    if target := wanted.get("price_target"):
        checks.append(abs(row["price"] - target) <= 0.1 * target)
    if words := wanted.get("mentions"):
        text = f" {normalize(row['text'])} "
        checks.append(any(f" {normalize(word)} " in text for word in words))
    if all(checks):
        return MAX_GRADE
    return 2 if 2 * sum(checks) >= len(checks) else 1


def _distance_grade(row: dict, points: list[Point], max_km: float | None) -> int:
    if row["latitude"] is None:
        return 0
    here = (row["latitude"], row["longitude"])
    km = min(distance_km(here, point) for point in points)
    if max_km is not None and km > max_km:
        return 0
    return next((grade for limit, grade in _DISTANCE_GRADES if km <= limit), 0)


def _target_grades(target: dict, corpus: Corpus) -> dict[int, int]:
    """Điểm của mọi tin với một địa điểm, dự án hoặc đường được hỏi."""
    rows = corpus.listings.values()
    match target:
        case {"project": name}:
            return {row["id"]: MAX_GRADE for row in corpus.in_project(name)}
        case {"street": name}:
            grades = {row["id"]: MAX_GRADE for row in rows if row["street"] == name}
            if not grades:
                raise EvaluationError(f"Không có tin nào trên đường {name}")
            return grades
        case {"same_ward_as": name}:
            wards = {row["ward_id"] for row in corpus.in_project(name)}
            return {row["id"]: MAX_GRADE for row in rows if row["ward_id"] in wards}
        case {"near_project": name}:
            members = [r for r in corpus.in_project(name) if r["latitude"] is not None]
            center = (
                median(r["latitude"] for r in members),
                median(r["longitude"] for r in members),
            )
            return {row["id"]: _distance_grade(row, [center], None) for row in rows}
        case {"near": names}:
            points = []
            for name in names:
                found = corpus.amenities.get(tuple(name.split(":", 1)))
                if not found:
                    raise EvaluationError(f"Không có địa điểm {name}")
                points += found
            limit = target.get("max_km")
            return {row["id"]: _distance_grade(row, points, limit) for row in rows}
    raise EvaluationError(f"Không hiểu đích {target}")


def grade(question: Question, corpus: Corpus) -> dict[int, int]:
    """Điểm 1 đến 3 của các tin đúng; tin không có trong kết quả là 0 điểm.

    Câu hỏi có nhiều địa điểm lấy điểm thấp nhất, vì tin phải gần tất cả.
    """
    targets = [_target_grades(target, corpus) for target in question.targets]
    grades = {}
    for listing_id, row in corpus.listings.items():
        if not satisfies(row, question, corpus):
            continue
        if targets:
            value = min(target.get(listing_id, 0) for target in targets)
        else:
            value = _preference_grade(row, question, corpus)
        if value:
            grades[listing_id] = value
    return grades
