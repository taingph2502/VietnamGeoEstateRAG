"""Bước 3: đọc tiện ích và nối mỗi tin với các tiện ích gần nhất."""

import csv
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from geoestate.domain.boundaries import Point, distance_km
from geoestate.domain.catalog import AMENITY_CATEGORIES
from geoestate.pipeline.models import Amenity, AmenityLink, Listing, PipelineError

PER_CATEGORY = 5
# Giới hạn đường chim bay, bằng mức mà `routes.csv` đã dùng.
MAX_STRAIGHT_KM = 7.0
# Tuyến đường chỉ dùng được khi xuất phát đúng vị trí của tin.
SAME_PLACE_KM = 0.05


@dataclass(frozen=True)
class Route:
    amenity_id: str
    straight_km: float
    driving_km: float
    driving_minutes: float


@dataclass
class Routes:
    """Tuyến đường của một tin, tính từ `origin`."""

    origin: Point
    items: list[Route]


def read_amenities(path: Path) -> dict[str, Amenity]:
    amenities = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            category = AMENITY_CATEGORIES.from_source(row["category"])
            if category is None:
                raise PipelineError(f"Tiện ích {row['osm_id']}: nhóm ngoài danh mục")
            amenities[row["osm_id"]] = Amenity(
                id=row["osm_id"],
                category=category.code,
                name=row["name"].strip() or None,
                address=row["address"].strip() or None,
                location=(float(row["latitude"]), float(row["longitude"])),
            )
    return amenities


def read_routes(path: Path) -> dict[int, Routes]:
    routes: dict[int, Routes] = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            if row["route_status"] != "ok":
                continue
            listing_id = int(row["listing_id"])
            origin = (float(row["listing_latitude"]), float(row["listing_longitude"]))
            routes.setdefault(listing_id, Routes(origin, [])).items.append(
                Route(
                    row["osm_id"],
                    float(row["straight_line_km"]),
                    float(row["driving_distance_km"]),
                    float(row["driving_duration_min"]),
                )
            )
    return routes


def _from_routes(listing: Listing, routes: Routes) -> list[AmenityLink]:
    links = []
    for route in routes.items:
        # Điểm đầu cuối bị kéo về mặt đường nên có tuyến ngắn hơn cả đường chim bay; bỏ số đó.
        usable = route.driving_km >= route.straight_km
        links.append(
            AmenityLink(
                listing.id,
                route.amenity_id,
                0,
                route.straight_km,
                route.driving_km if usable else None,
                route.driving_minutes if usable else None,
            )
        )
    return links


def _from_location(listing: Listing, amenities: Iterable[Amenity]) -> list[AmenityLink]:
    distances = ((a.id, distance_km(listing.location, a.location)) for a in amenities)
    return [
        AmenityLink(listing.id, amenity_id, 0, round(km, 4), None, None)
        for amenity_id, km in distances
        if km <= MAX_STRAIGHT_KM
    ]


def link_amenities(
    listings: Iterable[Listing],
    amenities: Mapping[str, Amenity],
    routes: Mapping[int, Routes],
) -> list[AmenityLink]:
    """Tối đa 5 tiện ích gần nhất mỗi nhóm cho từng tin có tọa độ."""
    result = []
    for listing in listings:
        if listing.location is None:
            continue
        known = routes.get(listing.id)
        if known and distance_km(known.origin, listing.location) <= SAME_PLACE_KM:
            links = _from_routes(listing, known)
        else:
            links = _from_location(listing, amenities.values())
        by_category = defaultdict(list)
        for link in links:
            if link.amenity_id not in amenities:
                raise PipelineError(f"Tin {listing.id}: tiện ích {link.amenity_id} không tồn tại")
            by_category[amenities[link.amenity_id].category].append(link)
        for category in sorted(by_category):
            nearest = sorted(
                by_category[category],
                key=lambda link: (link.driving_km or link.straight_km, link.amenity_id),
            )
            result += [
                replace(link, rank=rank)
                for rank, link in enumerate(nearest[:PER_CATEGORY], start=1)
            ]
    return result
