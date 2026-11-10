"""Bản ghi đi qua các bước của pipeline."""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from geoestate.domain.boundaries import Point
from geoestate.domain.text import normalize


class PipelineError(Exception):
    """Dữ liệu không đạt điều kiện của một bước; pipeline dừng trước khi ghi."""


class Flag(StrEnum):
    """Dấu hiệu chất lượng, lưu trong `quality_flags`."""

    PRICE_SUSPICIOUS = "price_suspicious"  # Giá không xác định được, đã để trống
    LOCATION_IMPUTED = "location_imputed"  # Tọa độ ước lượng từ các tin cùng địa chỉ
    LOCATION_MISSING = "location_missing"  # Không có tọa độ dùng được
    LOCATION_CONFLICT = "location_conflict"  # Tọa độ cách xa phường ghi trong địa chỉ
    WARD_FROM_LOCATION = "ward_from_location"  # Phường lấy theo ranh giới, khác địa chỉ
    WARD_MISSING = "ward_missing"  # Không xác định được phường


@dataclass(frozen=True)
class Project:
    name: str
    source_url: str


@dataclass(frozen=True)
class Street:
    ward_id: str
    normalized_name: str


@dataclass
class Listing:
    """Một tin. `stated_*` là địa danh đọc từ địa chỉ, chưa đối chiếu với tọa độ."""

    id: int
    title: str
    description: str
    source_url: str
    property_type: str
    price_billion: float | None
    area_m2: float | None
    bedrooms: int | None
    bathrooms: int | None
    floors: int | None
    frontage_m: float | None
    road_width_m: float | None
    legal_status: str | None
    furnishing: str | None
    house_direction: str | None
    balcony_direction: str | None
    features: list[str]
    address: str
    stated_ward: str
    stated_area: str
    street_name: str | None
    project: Project | None
    location: Point | None
    image_urls: list[str]
    posted_on: date
    expires_on: date | None
    flags: list[Flag] = field(default_factory=list)
    duplicate_of: int | None = None
    ward_id: str | None = None
    former_area: str | None = None
    cluster: str | None = None

    @property
    def street(self) -> Street | None:
        if self.street_name and self.ward_id:
            return Street(self.ward_id, normalize(self.street_name))
        return None


@dataclass(frozen=True)
class Amenity:
    id: str
    category: str
    name: str | None
    address: str | None
    location: Point


@dataclass(frozen=True)
class AmenityLink:
    listing_id: int
    amenity_id: str
    rank: int
    straight_km: float
    driving_km: float | None
    driving_minutes: float | None
