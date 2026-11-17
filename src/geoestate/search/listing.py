"""Tin dưới dạng mà phần tìm kiếm đọc từ PostgreSQL. Chỉ đọc."""

from dataclasses import dataclass
from datetime import date

import psycopg
from psycopg.rows import dict_row


@dataclass(frozen=True)
class NearbyAmenity:
    """Tiện ích gần nhất của một nhóm. `by_road` là False khi `km` là đường chim bay."""

    name: str | None
    km: float
    by_road: bool


@dataclass(frozen=True)
class FoundListing:
    id: int
    title: str
    source_url: str
    property_type: str
    price_billion: float | None
    area_m2: float | None
    bedrooms: int | None
    bathrooms: int | None
    floors: int | None
    legal_status: str | None
    furnishing: str | None
    house_direction: str | None
    features: list[str]
    address: str
    ward_id: str | None
    ward: str | None
    former_area: str | None
    project: str | None
    project_id: int | None
    street_id: int | None
    latitude: float | None
    longitude: float | None
    location_cluster: str | None
    image_urls: list[str]
    posted_on: date
    quality_flags: list[str]
    nearest: dict[str, NearbyAmenity]


_COLUMNS = """
    l.id, l.title, l.source_url, l.property_type, l.price_billion::float8 AS price_billion,
    l.area_m2::float8 AS area_m2, l.bedrooms, l.bathrooms, l.floors, l.legal_status, l.furnishing,
    l.house_direction, l.features, l.address, l.ward_id, w.name AS ward, f.name AS former_area,
    p.name AS project, l.project_id, l.street_id, l.latitude, l.longitude,
    l.location_cluster, l.image_urls, l.posted_on, l.quality_flags
"""

# Bảng dùng chung cho mọi truy vấn, để điều kiện lọc luôn tham chiếu được `l` và `f`.
FROM = """
    FROM listings l
    LEFT JOIN wards w ON w.id = l.ward_id
    LEFT JOIN former_areas f ON f.id = l.former_area_id
    LEFT JOIN projects p ON p.id = l.project_id
"""


def read_listings(connection: psycopg.Connection, ids: list[int]) -> dict[int, FoundListing]:
    nearest: dict[int, dict[str, NearbyAmenity]] = {listing_id: {} for listing_id in ids}
    rows = connection.execute(
        """
        SELECT DISTINCT ON (k.listing_id, a.category)
               k.listing_id, a.category, a.name, k.driving_km, k.straight_km
        FROM listing_amenities k JOIN amenities a ON a.id = k.amenity_id
        WHERE k.listing_id = ANY(%s)
        ORDER BY k.listing_id, a.category, coalesce(k.driving_km, k.straight_km), a.id
        """,
        (ids,),
    )
    for listing_id, category, name, driving_km, straight_km in rows:
        by_road = driving_km is not None
        km = driving_km if by_road else straight_km
        nearest[listing_id][category] = NearbyAmenity(name, km, by_road)
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(f"SELECT {_COLUMNS} {FROM} WHERE l.id = ANY(%s)", (ids,))
        return {row["id"]: FoundListing(**row, nearest=nearest[row["id"]]) for row in cursor}
