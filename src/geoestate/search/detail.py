"""Chi tiết đầy đủ của tin, dùng cho trang chi tiết và cho chat. Chỉ đọc."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import psycopg
from psycopg.rows import class_row, dict_row

from geoestate.search.listing import FoundListing, read_listings


@dataclass(frozen=True)
class Surrounding:
    """Một tiện ích quanh tin. `driving_km` trống thì chỉ biết đường chim bay."""

    category: str
    name: str | None
    straight_km: float
    driving_km: float | None
    driving_minutes: float | None
    latitude: float
    longitude: float


@dataclass(frozen=True)
class ListingDetail:
    listing: FoundListing
    description: str
    frontage_m: float | None
    road_width_m: float | None
    balcony_direction: str | None
    expires_on: date | None
    amenities: tuple[Surrounding, ...]


def _amenities(connection: psycopg.Connection, listing_id: int) -> tuple[Surrounding, ...]:
    with connection.cursor(row_factory=class_row(Surrounding)) as cursor:
        cursor.execute(
            """
            SELECT a.category, a.name, k.straight_km, k.driving_km, k.driving_minutes,
                   a.latitude, a.longitude
            FROM listing_amenities k JOIN amenities a ON a.id = k.amenity_id
            WHERE k.listing_id = %s
            ORDER BY a.category, coalesce(k.driving_km, k.straight_km), a.id
            """,
            (listing_id,),
        )
        return tuple(cursor)


def read_details(connection: psycopg.Connection, ids: Sequence[int]) -> dict[int, ListingDetail]:
    """Chi tiết theo thứ tự của `ids`; bỏ qua mã không có và tin đăng lại."""
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT id, description, frontage_m::float8 AS frontage_m,
                   road_width_m::float8 AS road_width_m, balcony_direction, expires_on
            FROM listings WHERE id = ANY(%s) AND duplicate_of IS NULL
            """,
            (list(ids),),
        )
        rows = {row.pop("id"): row for row in cursor}
    listings = read_listings(connection, list(rows))
    return {
        i: ListingDetail(listing=listings[i], amenities=_amenities(connection, i), **rows[i])
        for i in dict.fromkeys(ids)
        if i in rows
    }
