"""Dạng dữ liệu API nhận và trả. Mã danh mục luôn đi kèm tên hiển thị."""

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from geoestate.domain.catalog import (
    AMENITY_CATEGORIES,
    DIRECTIONS,
    FEATURES,
    FURNISHINGS,
    LEGAL_STATUSES,
    PROPERTY_TYPES,
    Catalog,
)
from geoestate.domain.places import PlaceDirectory, PlaceKind
from geoestate.search.conditions import (
    Condition,
    HasFeature,
    InRange,
    Near,
    OneOf,
    Strength,
)
from geoestate.search.detail import ListingDetail
from geoestate.search.explain import Check
from geoestate.search.listing import FoundListing
from geoestate.search.related import RelatedListings
from geoestate.search.service import SearchResponse, SearchResult
from geoestate.search.understand import in_places

MAX_ID = 2**63 - 1  # bigint của PostgreSQL
_PLACE_KINDS = (PlaceKind.WARD, PlaceKind.FORMER_AREA)


def _codes(catalog: Catalog):
    def check(code: str) -> str:
        if code not in catalog:
            raise ValueError("Mã ngoài danh mục")
        return code

    return Annotated[list[Annotated[str, AfterValidator(check)]], Field(max_length=30)]


Amount = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Count = Annotated[int, Field(ge=1, le=100)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Filters(Model):
    """Bộ lọc giao diện. Mọi mục đều bắt buộc với tin; mục trống thì không lọc."""

    property_types: _codes(PROPERTY_TYPES) = []
    price_min: Amount | None = None
    price_max: Amount | None = None
    area_min: Amount | None = None
    area_max: Amount | None = None
    bedrooms_min: Count | None = None
    bathrooms_min: Count | None = None
    places: Annotated[list[str], Field(max_length=50)] = []
    legal_statuses: _codes(LEGAL_STATUSES) = []
    furnishings: _codes(FURNISHINGS) = []
    house_directions: _codes(DIRECTIONS) = []
    features: _codes(FEATURES) = []
    near: _codes(AMENITY_CATEGORIES) = []

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        for low, high in ((self.price_min, self.price_max), (self.area_min, self.area_max)):
            if low is not None and high is not None and low > high:
                raise ValueError("Mức thấp nhất đang lớn hơn mức cao nhất")
        return self

    def conditions(self, directory: PlaceDirectory) -> list[Condition]:
        """Raises:
        ValueError: `places` có mã không tồn tại.
        """
        ranges = {
            "price_billion": (self.price_min, self.price_max),
            "area_m2": (self.area_min, self.area_max),
            "bedrooms": (self.bedrooms_min, None),
            "bathrooms": (self.bathrooms_min, None),
        }
        choices = {
            "property_type": self.property_types,
            "legal_status": self.legal_statuses,
            "furnishing": self.furnishings,
            "house_direction": self.house_directions,
        }
        found: list[Condition] = [
            InRange(field=field, low=low, high=high)
            for field, (low, high) in ranges.items()
            if low is not None or high is not None
        ]
        found += [
            OneOf(field=field, codes=tuple(codes)) for field, codes in choices.items() if codes
        ]
        if self.places:
            known = {f"{p.kind}:{p.id}": p for p in directory.places if p.kind in _PLACE_KINDS}
            if not known.keys() >= set(self.places):
                raise ValueError("Khu vực không tồn tại")
            found.append(in_places([known[i] for i in self.places], directory))
        found += [HasFeature(code=code) for code in self.features]
        found += [Near(category=c, km=AMENITY_CATEGORIES[c].near_km) for c in self.near]
        return found


class SearchRequest(Model):
    """`removed` là `key` của các điều kiện mà người dùng bỏ khỏi cách hiểu câu hỏi."""

    query: str = Field("", max_length=500)
    filters: Filters = Filters()
    removed: Annotated[list[Annotated[str, Field(max_length=300)]], Field(max_length=50)] = []
    limit: int = Field(20, ge=1, le=50)


class ChatMessage(Model):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(Model):
    """`listing_ids` là các tin đang hiển thị, theo thứ tự trên màn hình."""

    messages: list[ChatMessage] = Field(min_length=1, max_length=100)
    listing_ids: list[Annotated[int, Field(ge=1, le=MAX_ID)]] = Field([], max_length=100)

    @model_validator(mode="after")
    def _ends_with_question(self) -> Self:
        if self.messages[-1].role != "user" or not self.messages[-1].content.strip():
            raise ValueError("Tin nhắn cuối phải là câu hỏi của người dùng")
        return self


class OptionOut(BaseModel):
    code: str
    label: str


class NearbyOut(BaseModel):
    category: OptionOut
    name: str | None
    km: float
    by_road: bool


class ListingOut(BaseModel):
    id: int
    title: str
    source_url: str
    property_type: OptionOut
    price_billion: float | None
    area_m2: float | None
    bedrooms: int | None
    bathrooms: int | None
    floors: int | None
    legal_status: OptionOut | None
    furnishing: OptionOut | None
    house_direction: OptionOut | None
    features: list[OptionOut]
    address: str
    ward: str | None
    former_area: str | None
    project: str | None
    latitude: float | None
    longitude: float | None
    image_urls: list[str]
    posted_on: date
    quality_flags: list[str]
    nearest: list[NearbyOut]

    @classmethod
    def of(cls, listing: FoundListing) -> Self:
        plain = {
            name: getattr(listing, name)
            for name in cls.model_fields
            if name not in _CODED and name != "nearest"
        }
        coded = {name: _option(catalog, getattr(listing, name)) for name, catalog in _CODED.items()}
        nearest = [
            NearbyOut(
                category=_option(AMENITY_CATEGORIES, category),
                name=amenity.name,
                km=amenity.km,
                by_road=amenity.by_road,
            )
            for category, amenity in listing.nearest.items()
        ]
        return cls(**plain, **coded, nearest=nearest)


_CODED = {
    "property_type": PROPERTY_TYPES,
    "legal_status": LEGAL_STATUSES,
    "furnishing": FURNISHINGS,
    "house_direction": DIRECTIONS,
    "features": FEATURES,
}


def _option(catalog: Catalog, value: str | Sequence[str] | None):
    if value is None:
        return None
    if isinstance(value, str):
        return OptionOut(code=value, label=catalog[value].label)
    return [OptionOut(code=code, label=catalog[code].label) for code in value]


class ConditionOut(BaseModel):
    """`is_filter`: đến từ bộ lọc giao diện. `key` dùng để bỏ điều kiện qua `removed`."""

    key: str
    label: str
    strength: Strength
    is_filter: bool


class CheckOut(BaseModel):
    condition: str
    evidence: str

    @classmethod
    def all(cls, checks: Sequence[Check]) -> list[Self]:
        return [cls(condition=c.condition, evidence=c.evidence) for c in checks]


class ResultOut(BaseModel):
    """`is_exact`: đạt mọi điều kiện gốc. `relaxed` là điều kiện tin không đạt nên phải nới."""

    listing: ListingOut
    is_exact: bool
    explanation: str
    met: list[CheckOut]
    relaxed: list[CheckOut]
    missed: list[CheckOut]

    @classmethod
    def of(cls, result: SearchResult) -> Self:
        explanation = result.explanation
        return cls(
            listing=ListingOut.of(result.listing),
            is_exact=result.tier == 0,
            explanation=explanation.text,
            met=CheckOut.all(explanation.met),
            relaxed=CheckOut.all(explanation.relaxed),
            missed=CheckOut.all(explanation.missed),
        )


class SearchOut(BaseModel):
    conditions: list[ConditionOut]
    results: list[ResultOut]
    relaxations: list[str]
    notes: list[str]
    data_date: date
    degraded: list[str]

    @classmethod
    def of(cls, response: SearchResponse, filters: Sequence[Condition] = ()) -> Self:
        chosen = {condition.key for condition in filters}
        return cls(
            conditions=[
                ConditionOut(
                    key=c.key, label=c.label, strength=c.strength, is_filter=c.key in chosen
                )
                for c in response.conditions
            ],
            results=[ResultOut.of(result) for result in response.results],
            relaxations=list(response.relaxations),
            notes=list(response.notes),
            data_date=response.data_date,
            degraded=list(response.degraded),
        )


class AmenityOut(BaseModel):
    name: str | None
    straight_km: float
    driving_km: float | None
    driving_minutes: float | None
    latitude: float
    longitude: float


class AmenityGroupOut(BaseModel):
    category: OptionOut
    items: list[AmenityOut]


class DetailOut(BaseModel):
    listing: ListingOut
    description: str
    frontage_m: float | None
    road_width_m: float | None
    balcony_direction: OptionOut | None
    expires_on: date | None
    amenities: list[AmenityGroupOut]
    data_date: date

    @classmethod
    def of(cls, detail: ListingDetail, data_date: date) -> Self:
        groups = [
            AmenityGroupOut(
                category=_option(AMENITY_CATEGORIES, category.code),
                items=[
                    AmenityOut(**{name: getattr(a, name) for name in AmenityOut.model_fields})
                    for a in detail.amenities
                    if a.category == category.code
                ],
            )
            for category in AMENITY_CATEGORIES
        ]
        return cls(
            listing=ListingOut.of(detail.listing),
            description=detail.description,
            frontage_m=detail.frontage_m,
            road_width_m=detail.road_width_m,
            balcony_direction=_option(DIRECTIONS, detail.balcony_direction),
            expires_on=detail.expires_on,
            amenities=[group for group in groups if group.items],
            data_date=data_date,
        )


class RelatedItemOut(BaseModel):
    listing: ListingOut
    reasons: list[str]


class RelatedOut(BaseModel):
    items: list[RelatedItemOut]
    data_date: date
    degraded: list[str]

    @classmethod
    def of(cls, related: RelatedListings, data_date: date) -> Self:
        return cls(
            items=[
                RelatedItemOut(listing=ListingOut.of(i.listing), reasons=list(i.reasons))
                for i in related.items
            ],
            data_date=data_date,
            degraded=list(related.degraded),
        )


class PlaceOut(BaseModel):
    id: str
    label: str


class NearOptionOut(OptionOut):
    near_km: float


class ProviderOut(BaseModel):
    id: str
    label: str
    default_model: str
    key_url: str


class FiltersOut(BaseModel):
    property_types: list[OptionOut]
    legal_statuses: list[OptionOut]
    furnishings: list[OptionOut]
    house_directions: list[OptionOut]
    features: list[OptionOut]
    near: list[NearOptionOut]
    wards: list[PlaceOut]
    former_areas: list[PlaceOut]
    llm_providers: list[ProviderOut]
    data_date: date

    @classmethod
    def of(cls, directory: PlaceDirectory, providers: Mapping, data_date: date) -> Self:
        def options(catalog: Catalog) -> list[OptionOut]:
            return [OptionOut(code=o.code, label=o.label) for o in catalog]

        def places(kind: PlaceKind) -> list[PlaceOut]:
            return [
                PlaceOut(id=f"{p.kind}:{p.id}", label=p.name)
                for p in directory.places
                if p.kind is kind
            ]

        return cls(
            property_types=options(PROPERTY_TYPES),
            legal_statuses=options(LEGAL_STATUSES),
            furnishings=options(FURNISHINGS),
            house_directions=options(DIRECTIONS),
            features=options(FEATURES),
            near=[
                NearOptionOut(code=c.code, label=c.label, near_km=c.near_km)
                for c in AMENITY_CATEGORIES
            ],
            wards=places(PlaceKind.WARD),
            former_areas=places(PlaceKind.FORMER_AREA),
            llm_providers=[
                ProviderOut(id=i, label=p.label, default_model=p.default_model, key_url=p.key_url)
                for i, p in providers.items()
            ],
            data_date=data_date,
        )


class ErrorOut(BaseModel):
    code: str
    message: str
