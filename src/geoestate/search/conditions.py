"""Các điều kiện tìm kiếm.

Mỗi điều kiện biết tự lọc trong SQL, tự kiểm tra trên một tin đã đọc, tự chấm điểm và tự nêu bằng
chứng, nên bộ lọc, xếp hạng và câu giải thích không thể hiểu khác nhau.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Self

from geoestate.domain.catalog import (
    AMENITY_CATEGORIES,
    DIRECTIONS,
    FEATURES,
    FURNISHINGS,
    LEGAL_STATUSES,
    PROPERTY_GROUPS,
    PROPERTY_TYPES,
)
from geoestate.search.listing import FoundListing


class Strength(StrEnum):
    REQUIRED = "required"  # Lọc
    PREFERRED = "preferred"  # Cộng điểm
    EXCLUDED = "excluded"  # Lọc bỏ


def exclusion_key(subject: str, strength: Strength) -> str:
    return f"not:{subject}" if strength is Strength.EXCLUDED else subject


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def number(value: float) -> str:
    """Số theo cách viết Việt Nam: 3.80 -> "3,8"."""
    return f"{value:,.2f}".rstrip("0").rstrip(".").translate(str.maketrans(",.", ".,"))


@dataclass(frozen=True, kw_only=True)
class Condition(ABC):
    """`locked`: không được nới, vì đến từ bộ lọc giao diện hoặc có từ "bắt buộc", "phải"."""

    strength: Strength = Strength.REQUIRED
    locked: bool = False

    @abstractmethod
    def sql(self) -> tuple[str, list]:
        """Biểu thức SQL và tham số; NULL được coi là không thỏa."""

    @abstractmethod
    def matches(self, listing: FoundListing) -> bool:
        """Cùng ý nghĩa với `sql`."""

    @property
    @abstractmethod
    def subject(self) -> str:
        """Hai điều kiện cùng chủ đề thì mâu thuẫn hoặc thay thế nhau."""

    @property
    def key(self) -> str:
        """Tên cố định của điều kiện trong một câu hỏi, để người dùng bỏ đúng điều kiện đó."""
        return exclusion_key(self.subject, self.strength)

    def satisfied_by(self, listing: FoundListing) -> bool:
        """Tin đúng ý người dùng, kể cả khi điều kiện là loại trừ."""
        return self.matches(listing) != (self.strength is Strength.EXCLUDED)

    @property
    def label(self) -> str:
        """Điều kiện viết thành lời, để người dùng kiểm tra cách hiểu."""
        if self.strength is Strength.EXCLUDED:
            return f"Không {lower_first(self._words)}"
        return self._words

    @property
    @abstractmethod
    def _words(self) -> str:
        """Nội dung điều kiện, chưa tính loại trừ."""

    @abstractmethod
    def evidence(self, listing: FoundListing) -> str:
        """Dữ liệu của tin liên quan tới điều kiện này."""

    def score(self, listing: FoundListing) -> float | None:
        """Điểm từ 0 đến 1 để xếp hạng, hoặc None nếu điều kiện chỉ dùng để lọc."""
        if self.strength is Strength.PREFERRED:
            return float(self.matches(listing))
        return None


_FIELDS = {
    # trường: (tên hiển thị, đơn vị)
    "price_billion": ("Giá", " tỷ"),
    "area_m2": ("Diện tích", " m²"),
    "bedrooms": ("", " phòng ngủ"),
    "bathrooms": ("", " phòng tắm"),
    "floors": ("", " tầng"),
}


@dataclass(frozen=True, kw_only=True)
class InRange(Condition):
    """Trường số nằm trong khoảng; `target` là mức người dùng nói "khoảng"."""

    field: str
    low: float | None = None
    high: float | None = None
    target: float | None = None

    def __post_init__(self):
        if self.field not in _FIELDS:
            raise ValueError(f"Trường không hỗ trợ: {self.field}")

    @property
    def subject(self):
        return self.field

    def sql(self):
        parts, parameters = [], []
        for operator, bound in ((">=", self.low), ("<=", self.high)):
            if bound is not None:
                parts.append(f"l.{self.field} {operator} %s")
                parameters.append(bound)
        return " AND ".join(parts) or "TRUE", parameters

    def matches(self, listing):
        value = getattr(listing, self.field)
        if self.low is None and self.high is None:
            return True
        return (
            value is not None
            and (self.low is None or value >= self.low)
            and (self.high is None or value <= self.high)
        )

    def score(self, listing):
        if self.target is None:
            return super().score(listing)
        value = getattr(listing, self.field)
        if value is None:
            return 0.0
        return max(0.0, 1 - abs(value - self.target) / (APPROXIMATE * self.target))

    @property
    def _words(self):
        name, unit = _FIELDS[self.field]
        if self.target is not None:
            text = f"khoảng {number(self.target)}"
        elif self.low is None:
            text = f"tối đa {number(self.high)}"
        elif self.high is None:
            text = f"từ {number(self.low)}"
        elif self.low == self.high:
            text = number(self.low)
        else:
            text = f"{number(self.low)}–{number(self.high)}"
        return f"{name} {text}{unit}".strip()

    def evidence(self, listing):
        name, unit = _FIELDS[self.field]
        value = getattr(listing, self.field)
        if value is None:
            return f"Tin không ghi {(name or unit).strip().lower()}"
        return f"{name} {number(value)}{unit}".strip()

    def widened(self, ratio: float) -> Self:
        return replace(
            self,
            low=None if self.low is None else self.low * (1 - ratio),
            high=None if self.high is None else self.high * (1 + ratio),
        )


# "Khoảng 5 tỷ" là trong ±30%.
APPROXIMATE = 0.3


def around(field: str, target: float, **options) -> InRange:
    return InRange(
        field=field,
        low=target * (1 - APPROXIMATE),
        high=target * (1 + APPROXIMATE),
        target=target,
        **options,
    )


_CATALOGS = {
    "property_type": PROPERTY_TYPES,
    "legal_status": LEGAL_STATUSES,
    "furnishing": FURNISHINGS,
    "house_direction": DIRECTIONS,
}


@dataclass(frozen=True, kw_only=True)
class OneOf(Condition):
    """Trường danh mục nhận một trong các mã."""

    field: str
    codes: tuple[str, ...]

    def __post_init__(self):
        unknown = [code for code in self.codes if code not in _CATALOGS[self.field]]
        if unknown:
            raise ValueError(f"Mã ngoài danh mục {self.field}: {unknown}")

    @property
    def subject(self):
        return self.field

    def sql(self):
        return f"l.{self.field} = ANY(%s)", [list(self.codes)]

    def matches(self, listing):
        return getattr(listing, self.field) in self.codes

    @property
    def _words(self):
        for name, codes in PROPERTY_GROUPS.items():
            if self.field == "property_type" and set(codes) == set(self.codes):
                return name.capitalize()
        labels = [_CATALOGS[self.field][code].label for code in self.codes]
        prefix = "Hướng " if self.field == "house_direction" else ""
        return prefix + " hoặc ".join(labels)

    def evidence(self, listing):
        code = getattr(listing, self.field)
        prefix = "Hướng " if self.field == "house_direction" else ""
        return prefix + _CATALOGS[self.field][code].label if code else "Tin không ghi"


@dataclass(frozen=True, kw_only=True)
class InPlaces(Condition):
    """Tin nằm trong một trong các phường, hoặc có quận/huyện cũ thuộc danh sách."""

    names: tuple[str, ...]
    ward_ids: tuple[str, ...] = ()
    former_areas: tuple[str, ...] = ()

    @property
    def subject(self):
        return "places"

    def sql(self):
        return "(l.ward_id = ANY(%s) OR f.name = ANY(%s))", [
            list(self.ward_ids),
            list(self.former_areas),
        ]

    def matches(self, listing):
        return listing.ward_id in self.ward_ids or listing.former_area in self.former_areas

    @property
    def _words(self):
        return "Ở " + " hoặc ".join(self.names)

    def evidence(self, listing):
        former = f" ({listing.former_area} cũ)" if listing.former_area else ""
        return f"{listing.ward or 'Chưa rõ phường'}{former}"


@dataclass(frozen=True, kw_only=True)
class Near(Condition):
    """Tiện ích gần nhất của nhóm cách tin không quá `km`.

    Tin không có tọa độ thì không biết gần hay xa, nên không đạt cả "gần" lẫn "không gần".
    """

    category: str
    km: float

    @property
    def subject(self):
        return f"near:{self.category}"

    def sql(self):
        return (
            # IN với truy vấn con độc lập chỉ quét bảng liên kết một lần cho mọi tin.
            "CASE WHEN l.latitude IS NULL THEN %s ELSE"
            " l.id IN (SELECT k.listing_id FROM listing_amenities k"
            " JOIN amenities a ON a.id = k.amenity_id WHERE a.category = %s"
            " AND coalesce(k.driving_km, k.straight_km) <= %s) END",
            [self._if_unknown, self.category, self.km],
        )

    @property
    def _if_unknown(self) -> bool:
        return self.strength is Strength.EXCLUDED

    def matches(self, listing):
        if listing.latitude is None:
            return self._if_unknown
        amenity = listing.nearest.get(self.category)
        return amenity is not None and amenity.km <= self.km

    def score(self, listing):
        if self.strength is Strength.EXCLUDED:
            return None
        amenity = listing.nearest.get(self.category)
        # 1 khi ở ngay cạnh, 0,5 ở đúng ngưỡng "gần", 0 từ hai lần ngưỡng.
        return max(0.0, 1 - amenity.km / (2 * self.km)) if amenity else 0.0

    @property
    def label(self):
        if self.strength is Strength.EXCLUDED:
            name = lower_first(AMENITY_CATEGORIES[self.category].label)
            return f"Cách {name} trên {number(self.km)} km"
        return self._words

    @property
    def _words(self):
        name = lower_first(AMENITY_CATEGORIES[self.category].label)
        return f"Cách {name} không quá {number(self.km)} km"

    def evidence(self, listing):
        category = AMENITY_CATEGORIES[self.category].label
        amenity = listing.nearest.get(self.category)
        if amenity is None:
            return f"Không có dữ liệu {lower_first(category)} gần tin"
        name = f"{category} {amenity.name}" if amenity.name else f"{category} chưa có tên"
        if amenity.name and amenity.name.lower().split()[0] == category.lower().split()[0]:
            name = amenity.name
        path = "đường đi" if amenity.by_road else "đường chim bay"
        return f"{name} cách {number(amenity.km)} km ({path})"

    def widened(self, ratio: float) -> Self:
        return replace(self, km=self.km * (1 + ratio))


@dataclass(frozen=True, kw_only=True)
class HasFeature(Condition):
    """Tin có nhắc tới tiện nghi. Không nhắc tới không có nghĩa là không có."""

    code: str

    def __post_init__(self):
        if self.code not in FEATURES:
            raise ValueError(f"Tiện nghi ngoài danh mục: {self.code}")

    @property
    def subject(self):
        return f"feature:{self.code}"

    def sql(self):
        return "l.features @> ARRAY[%s]", [self.code]

    def matches(self, listing):
        return self.code in listing.features

    @property
    def _words(self):
        return f"Có {lower_first(FEATURES[self.code].label)}"

    def evidence(self, listing):
        label = lower_first(FEATURES[self.code].label)
        return f"Tin nhắc tới {label}" if self.matches(listing) else f"Tin không nhắc tới {label}"


@dataclass(frozen=True, kw_only=True)
class BelongsTo(Condition):
    """Tin thuộc một dự án hoặc con đường có tên."""

    field: str  # "project_id" hoặc "street_id"
    ids: tuple[int, ...]
    name: str

    def __post_init__(self):
        if self.field not in ("project_id", "street_id"):
            raise ValueError(f"Trường không hỗ trợ: {self.field}")

    @property
    def subject(self):
        return f"entity:{self.name}"

    def sql(self):
        return f"l.{self.field} = ANY(%s)", [list(self.ids)]

    def matches(self, listing):
        return getattr(listing, self.field) in self.ids

    @property
    def _words(self):
        return f"Thuộc {self.name}" if self.field == "project_id" else f"Trên đường {self.name}"

    def evidence(self, listing):
        if self.field == "project_id":
            return f"Dự án {listing.project}" if listing.project else "Tin không ghi dự án"
        return listing.address
