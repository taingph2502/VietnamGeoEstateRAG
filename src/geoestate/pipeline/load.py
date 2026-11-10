"""Bước 5: nạp PostgreSQL trong một transaction.

Người đang đọc vẫn thấy dữ liệu cũ cho tới khi transaction hoàn tất; lỗi giữa chừng thì không có
gì thay đổi.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from importlib.resources import files

import psycopg
from psycopg.types.json import Jsonb

from geoestate.domain.places import Place, PlaceKind
from geoestate.domain.text import normalize
from geoestate.pipeline.embed import body, heading, search_text
from geoestate.pipeline.models import Amenity, AmenityLink, Listing, PipelineError


@dataclass(frozen=True)
class Dataset:
    """Kết quả các bước trước, sẵn sàng để nạp."""

    data_date: date
    input_hash: str
    embedding_model: str
    places: Sequence[Place]
    listings: Sequence[Listing]
    amenities: Sequence[Amenity]
    links: Sequence[AmenityLink]
    vectors: Mapping[int, Sequence[float]]


def _place_rows(places: Iterable[Place]) -> tuple[list, list, list, dict[str, int]]:
    wards = [(p.id, p.name, normalize(p.name)) for p in places if p.kind is PlaceKind.WARD]
    areas = sorted((p for p in places if p.kind is PlaceKind.FORMER_AREA), key=lambda p: p.name)
    area_ids = {area.name: number for number, area in enumerate(areas, start=1)}
    area_rows = [
        (area_ids[area.name], area.name, normalize(area.name), area.level) for area in areas
    ]
    mapping = [(ward_id, area_ids[area.name]) for area in areas for ward_id in area.ward_ids]
    return wards, area_rows, mapping, area_ids


def _street_rows(listings: Iterable[Listing]) -> tuple[list, dict]:
    """Mỗi đường trong một phường là một dòng; tên hiển thị là cách viết phổ biến nhất."""
    spellings: dict = {}
    for listing in listings:
        if listing.street:
            spellings.setdefault(listing.street, Counter())[listing.street_name] += 1
    ordered = sorted(spellings, key=lambda s: (s.ward_id, s.normalized_name))
    ids = {street: number for number, street in enumerate(ordered, start=1)}
    rows = []
    for street, number in ids.items():
        name = min(spellings[street].items(), key=lambda item: (-item[1], item[0]))[0]
        rows.append((number, street.ward_id, name, street.normalized_name))
    return rows, ids


def _project_rows(listings: Iterable[Listing]) -> tuple[list, dict[str, int]]:
    """Một dự án là một đường dẫn trên trang nguồn; tên khác nhau có thể trùng."""
    names = {p.source_url: p.name for p in (item.project for item in listings) if p}
    ids = {url: number for number, url in enumerate(sorted(names), start=1)}
    return [(ids[url], names[url], normalize(names[url]), url) for url in ids], ids


def _vector(values: Sequence[float] | None) -> str | None:
    return None if values is None else "[" + ",".join(f"{v:.7g}" for v in values) + "]"


_LISTING_COLUMNS = (
    "id",
    "title",
    "description",
    "source_url",
    "property_type",
    "price_billion",
    "area_m2",
    "bedrooms",
    "bathrooms",
    "floors",
    "frontage_m",
    "road_width_m",
    "legal_status",
    "furnishing",
    "house_direction",
    "balcony_direction",
    "features",
    "address",
    "ward_id",
    "former_area_id",
    "street_id",
    "project_id",
    "latitude",
    "longitude",
    "location_cluster",
    "image_urls",
    "posted_on",
    "expires_on",
    "quality_flags",
    "duplicate_of",
    "search_text",
    "embedding",
)

_INSERT_LISTING = f"""
    INSERT INTO listings ({", ".join(_LISTING_COLUMNS)}, search_vector)
    VALUES (
        {", ".join(f"%({name})s" for name in _LISTING_COLUMNS)},
        setweight(to_tsvector('simple', %(heading)s), 'A')
            || setweight(to_tsvector('simple', %(body)s), 'C')
    )
"""


def _listing_row(
    listing: Listing, areas: dict, streets: dict, projects: dict, vector: Sequence[float] | None
) -> dict:
    latitude, longitude = listing.location or (None, None)
    row = {name: getattr(listing, name, None) for name in _LISTING_COLUMNS}
    return row | {
        "former_area_id": areas.get(listing.former_area),
        "street_id": streets.get(listing.street),
        "project_id": projects[listing.project.source_url] if listing.project else None,
        "latitude": latitude,
        "longitude": longitude,
        "location_cluster": listing.cluster,
        "quality_flags": [flag.value for flag in listing.flags],
        "search_text": search_text(listing),
        "embedding": _vector(vector),
        "heading": normalize(heading(listing)),
        "body": normalize(body(listing)),
    }


def _copy(cursor: psycopg.Cursor, table: str, rows: Iterable[tuple]) -> None:
    with cursor.copy(f"COPY {table} FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)


def load(connection: psycopg.Connection, data: Dataset) -> dict[str, int]:
    """Thay toàn bộ nội dung cơ sở dữ liệu; trả về số dòng từng bảng."""
    wards, area_rows, mapping, areas = _place_rows(data.places)
    street_rows, streets = _street_rows(data.listings)
    project_rows, projects = _project_rows(data.listings)
    listing_rows = [
        _listing_row(listing, areas, streets, projects, data.vectors.get(listing.id))
        for listing in data.listings
    ]
    amenity_rows = [
        (a.id, a.category, a.name, normalize(a.name) if a.name else None, a.address, *a.location)
        for a in data.amenities
    ]
    link_rows = [
        (k.listing_id, k.amenity_id, k.rank, k.straight_km, k.driving_km, k.driving_minutes)
        for k in data.links
    ]
    expected = {
        "wards": len(wards),
        "former_areas": len(area_rows),
        "ward_former_areas": len(mapping),
        "streets": len(street_rows),
        "projects": len(project_rows),
        "listings": len(listing_rows),
        "amenities": len(amenity_rows),
        "listing_amenities": len(link_rows),
    }

    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute(files(__package__).joinpath("schema.sql").read_text(encoding="utf-8"))
        _copy(cursor, "wards", wards)
        _copy(cursor, "former_areas", area_rows)
        _copy(cursor, "ward_former_areas", mapping)
        _copy(cursor, "streets", street_rows)
        _copy(cursor, "projects", project_rows)
        cursor.executemany(_INSERT_LISTING, listing_rows)
        _copy(cursor, "amenities", amenity_rows)
        _copy(cursor, "listing_amenities", link_rows)
        for table, count in expected.items():
            actual = cursor.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            if actual != count:
                raise PipelineError(f"Bảng {table} có {actual} dòng, cần {count}")
        cursor.execute(
            "INSERT INTO build_info (data_date, input_hash, embedding_model, row_counts) "
            "VALUES (%s, %s, %s, %s)",
            (data.data_date, data.input_hash, data.embedding_model, Jsonb(expected)),
        )
    connection.execute("ANALYZE")
    return expected
