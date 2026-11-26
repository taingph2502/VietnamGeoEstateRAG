"""Hiểu câu hỏi tiếng Việt bằng luật và từ điển, không dùng LLM."""

import re
import unicodedata
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, replace

from geoestate.domain.catalog import (
    AMENITY_CATEGORIES,
    DIRECTIONS,
    FEATURES,
    FURNISHINGS,
    LEGAL_STATUSES,
    PROPERTY_GROUPS,
    PROPERTY_TYPES,
)
from geoestate.domain.places import Place, PlaceDirectory, PlaceHit, PlaceKind
from geoestate.domain.text import PhraseIndex, fold, split_words
from geoestate.search.conditions import (
    BelongsTo,
    Condition,
    HasFeature,
    InPlaces,
    InRange,
    Near,
    OneOf,
    Strength,
    around,
)
from geoestate.search.entities import (
    Entity,
    EntityHit,
    EntityIndex,
    EntityKind,
    Mention,
    Relation,
)


@dataclass(frozen=True)
class Understanding:
    """Cách hệ thống hiểu câu hỏi.

    Attributes:
        mentions: Dự án, đường, địa điểm được gọi tên.
        text: Phần chữ còn lại sau khi bỏ điều kiện lọc và từ đệm, dùng cho tìm toàn văn.
        is_rental: Người dùng hỏi thuê nhà, hệ thống không hỗ trợ.
    """

    conditions: tuple[Condition, ...]
    text: str
    mentions: tuple[Mention, ...] = ()
    is_rental: bool = False

    def without(self, keys: Collection[str]) -> "Understanding":
        """Bỏ các điều kiện và thực thể có `key` trong danh sách."""
        dropped = {
            word.folded
            for mention in self.mentions
            if mention.key in keys
            for word in split_words(mention.entity.name)
        }
        return replace(
            self,
            conditions=tuple(c for c in self.conditions if c.key not in keys),
            mentions=tuple(m for m in self.mentions if m.key not in keys),
            text=" ".join(word for word in self.text.split() if word not in dropped),
        )


@dataclass(frozen=True)
class _Found:
    """Điều kiện đọc được cùng đoạn chữ sinh ra nó."""

    condition: Condition | None  # None: người dùng nói không cần, chỉ bỏ chữ
    start: int
    end: int


# ---------------------------------------------------------------- Mức độ của một điều kiện

_EXCLUDE = re.compile(
    r"\b(?:khong|tru|ngoai|ngoai tru|loai tru|tranh|dung|chang)"
    r"(?:\s+(?:lay|muon|phai|thich|thuoc|o|gan|sat|canh|co|nam|la|mua|tim|chon|xem|khu|khu vuc"
    r"|cac|loai|can|nha|du an))*\s*$"
)
_IRRELEVANT = re.compile(
    r"\bkhong\s+(?:can|nhat thiet|quan trong|yeu cau|bat buoc)(?:\s+(?:phai|co|gan|o|la))*\s*$"
)
_PREFER = re.compile(r"\b(?:uu tien|neu duoc|mong muon|cang)\b[^,.;]*$")
_MUST = re.compile(r"(?<!khong )\b(?:phai|bat buoc|nhat dinh)\b[^,.;]*$")
_MUST_AFTER = re.compile(r"^[^,.;]{0,12}\bbat buoc\b")
_JOINED = re.compile(r"\s*(?:,|/|&|va|hoac|hay|voi)?\s*")

_IGNORED = object()


def _strength(low: str, start: int, end: int, default: Strength):
    """Mức độ của đoạn `low[start:end]`; `_IGNORED` nếu người dùng nói không cần."""
    before = low[:start]
    if _IRRELEVANT.search(before):
        return _IGNORED, False
    if _EXCLUDE.search(before):
        return Strength.EXCLUDED, False
    if _MUST.search(before) or _MUST_AFTER.search(low[end:]):
        return Strength.REQUIRED, True
    if _PREFER.search(before):
        return Strength.PREFERRED, False
    return default, False


# ---------------------------------------------------------------- Số: giá, diện tích, số phòng

_NUMBER = r"(?<![\w.,])(\d+(?:[.,]\d+)?)"
_UPPER = (
    r"khong vuot qua|khong qua|khong hon|toi da|duoi|it hon|nho hon|thap hon|re hon|chua toi"
    r"|chua den|max|<=|<"
)
_LOWER = r"khong duoi|it nhat|toi thieu|tren|tu|hon|lon hon|cao hon|min|>=|>"
_ABOUT = r"tren duoi|khoang|tam|xap xi|quanh|gan|~"
_FILLER = r"(?:\s+(?:gia|muc|la|khoang|tam|co|den))*"
_UPPER_AFTER = r"tro xuong|do lai|tro lai|do xuong|quay dau"
_LOWER_AFTER = r"tro len|do len"

_PRICE_UNIT = r"(?P<{0}>ty|ti|trieu|tr)(?=\b|\d)(?!\s*/)"
_AREA_UNIT = r"(?P<{0}>m2|m²|met vuong|mvuong)(?!\w)"
_COUNT_UNITS = {
    "bedrooms": r"(?P<{0}>phong ngu|pn|phong(?!\s*(?:tam|khach|ve sinh|gym|kham|tro|tap)))(?!\w)",
    "bathrooms": r"(?P<{0}>phong tam|phong ve sinh|nha ve sinh|wc|toilet|nvs)(?!\w)",
    "floors": r"(?P<{0}>tang)(?!\w)",
}
_DIGIT_WORDS = {
    "mot": 1,
    "hai": 2,
    "ba": 3,
    "bon": 4,
    "nam": 5,
    "sau": 6,
    "bay": 7,
    "tam": 8,
    "chin": 9,
}
_WORD_COUNT = re.compile(
    rf"(?<!muoi )\b({'|'.join(_DIGIT_WORDS)})(?=\s+(?:phong|pn|wc|toilet|nha ve sinh|ty)\b)"
)


@dataclass(frozen=True)
class _Range:
    low: float | None
    high: float | None
    about: float | None  # Số đứng một mình hoặc sau "khoảng"
    start: int
    end: int


def _ranges(low: str, unit: str, extra: str = "") -> Iterator[_Range]:
    """Các khoảng số mang đơn vị `unit`: "từ 3 đến 5 tỷ", "dưới 4 tỷ", "70m2 trở lên"."""
    between = re.compile(
        rf"(?:\b(?:{_LOWER}|{_ABOUT})\s*)?{_NUMBER}\s*(?:{unit.format('u1')})?"
        rf"\s*(?:den|toi|-|–)\s*{_NUMBER}\s*{unit.format('u2')}"
    )
    single = re.compile(
        rf"(?:(?P<upper>(?<!\w)(?:{_UPPER}))|(?P<about>(?<!\w)(?:{_ABOUT}))"
        rf"|(?P<lower>(?<!\w)(?:{_LOWER})))?{_FILLER}\s*{_NUMBER}\s*{unit.format('u')}{extra}"
        rf"(?:\s*(?:(?P<upper_after>{_UPPER_AFTER})|(?P<lower_after>{_LOWER_AFTER}))\b)?"
    )
    taken = []
    for match in between.finditer(low):
        first, second = _value(match[1]), _value(match[3])
        first_unit = match["u1"] or match["u2"]
        a, b = _scale(first, first_unit), _scale(second, match["u2"])
        if a > b:  # "800 - 1,2 tỷ"
            a = _scale(first, "trieu")
        if a <= b:
            taken.append(range(match.start(), match.end()))
            yield _Range(a, b, None, match.start(), match.end())
    for match in single.finditer(low):
        if any(match.start(4) in span for span in taken):
            continue
        value = _scale(_value(match[4]), match["u"])
        if extra:
            value += _price_tail(match)
        span = (match.start(), match.end())
        if match["upper"] or match["upper_after"]:
            yield _Range(None, value, None, *span)
        elif (match["lower"] or match["lower_after"]) and not match["about"]:
            yield _Range(value, None, None, *span)
        else:
            yield _Range(None, None, value, *span)


# "5 tỷ 2", "5 tỷ 200 triệu", "5 tỷ rưỡi". Số lẻ chỉ nhận khi sau đó không phải là đơn vị khác.
_PRICE_TAIL = (
    r"(?:\s*(?P<half>ruoi)\b|\s*(?P<million>\d{1,3})\s*(?:trieu|tr)\b"
    r"|\s*(?P<tenth>\d{1,3})(?=\s*(?:$|[,.;|]|tro|do|o|tai|gan|co)))?"
)


def _price_tail(match: re.Match) -> float:
    if match["u"] not in ("ty", "ti"):
        return 0.0
    if match["half"]:
        return 0.5
    if match["million"]:
        return int(match["million"]) / 1000
    if match["tenth"]:
        return int(match["tenth"]) / 10 ** len(match["tenth"])
    return 0.0


def _value(text: str) -> float:
    return float(text.replace(",", "."))


def _scale(value: float, unit: str) -> float:
    return value / 1000 if unit in ("trieu", "tr") else value


def _merge(ranges: list[_Range]) -> tuple[float | None, float | None, float | None]:
    lows = [r.low for r in ranges if r.low is not None]
    highs = [r.high for r in ranges if r.high is not None]
    abouts = [r.about for r in ranges if r.about is not None]
    return max(lows, default=None), min(highs, default=None), abouts[0] if abouts else None


def _numbers(low: str) -> list[_Found]:
    """Điều kiện về giá, diện tích, số phòng và số tầng."""
    # Đổi chữ số viết bằng chữ, giữ nguyên độ dài để vị trí không lệch.
    low = _WORD_COUNT.sub(lambda m: str(_DIGIT_WORDS[m[1]]).rjust(len(m[1])), low)
    found = []
    units = {"price_billion": _PRICE_UNIT, "area_m2": _AREA_UNIT, **_COUNT_UNITS}
    for field, unit in units.items():
        ranges = list(_ranges(low, unit, _PRICE_TAIL if field == "price_billion" else ""))
        if not ranges:
            continue
        minimum, maximum, about = _merge(ranges)
        start, end = ranges[0].start, ranges[0].end
        strength, locked = _strength(low, start, end, Strength.REQUIRED)
        if strength is _IGNORED or strength is Strength.EXCLUDED:
            strength = Strength.REQUIRED
        options = {"strength": strength, "locked": locked}
        if minimum is None and maximum is None:
            if field in ("price_billion", "area_m2"):
                condition = around(field, about, **options)
            elif field == "bathrooms":
                # Thêm phòng tắm không làm tin kém phù hợp, khác với số phòng ngủ.
                condition = InRange(field=field, low=about, **options)
            else:
                condition = InRange(field=field, low=about, high=about, **options)
        else:
            condition = InRange(field=field, low=minimum, high=maximum, **options)
        found += [_Found(condition, r.start, r.end) for r in ranges]
    return found


# ---------------------------------------------------------------- Địa danh


def _choose(hit: PlaceHit) -> list[Place]:
    """Các nơi mà tên này muốn nói tới khi không có ngữ cảnh nào khác."""
    kinds = {place.kind for place in hit.places}
    if PlaceKind.COMMON_AREA in kinds:
        return [p for p in hit.places if p.kind is PlaceKind.COMMON_AREA]
    if hit.has_level and PlaceKind.WARD in kinds:
        return [p for p in hit.places if p.kind is PlaceKind.WARD]
    if PlaceKind.FORMER_AREA in kinds:
        return [p for p in hit.places if p.kind is not PlaceKind.FORMER_WARD]
    return list(hit.places)


def _resolve(low: str, hits: list[PlaceHit]) -> list[tuple[PlaceHit, list[Place]]]:
    """Dùng quận đi kèm để hiểu đúng phường: "An Phú Quận 2" không phải An Phú ở Thuận An."""
    areas = [h for h in hits if all(p.kind is PlaceKind.FORMER_AREA for p in h.places)]
    absorbed = set()
    resolved = []
    for hit in hits:
        places = _choose(hit)
        for area in areas:
            if area is hit or hit in areas:
                continue
            between = low[min(hit.end, area.end) : max(hit.start, area.start)]
            if re.search(r"\b(?:hoac|hay|va)\b", between):
                continue
            wards = {ward_id for p in area.places for ward_id in p.ward_ids}
            inside = [
                p
                for p in hit.places
                if p.kind is not PlaceKind.FORMER_AREA and not wards.isdisjoint(p.ward_ids)
            ]
            if inside:
                current = [p for p in inside if p.kind is PlaceKind.WARD]
                places = current or inside
                absorbed.add(area)
        resolved.append((hit, places))
    return [(hit, places) for hit, places in resolved if hit not in absorbed]


def in_places(places: Iterable[Place], directory: PlaceDirectory, **options) -> InPlaces:
    names, ward_ids, areas = [], [], []
    for place in places:
        if place.kind is PlaceKind.FORMER_AREA:
            areas.append(place.name)
            areas += [p.name for p in directory.places if p.parent == place.name and p.level]
            name = f"{place.name} cũ"
        else:
            ward_ids += place.ward_ids
            old = place.kind is PlaceKind.FORMER_WARD
            name = f"{place.name} cũ ({place.parent})" if old else place.name
        names.append(name)
    return InPlaces(
        names=tuple(dict.fromkeys(names)),
        ward_ids=tuple(dict.fromkeys(ward_ids)),
        former_areas=tuple(dict.fromkeys(areas)),
        **options,
    )


def _places(text: str, low: str, directory: PlaceDirectory) -> list[_Found]:
    groups: dict[tuple, list[tuple[PlaceHit, list[Place]]]] = {}
    previous = None
    ignored = []
    for hit, places in _resolve(low, directory.find(text)):
        strength, locked = _strength(low, hit.start, hit.end, Strength.REQUIRED)
        if previous and _JOINED.fullmatch(low[previous[0].end : hit.start]):
            strength, locked = previous[1]
        previous = (hit, (strength, locked))
        if strength is _IGNORED:
            ignored.append(_Found(None, hit.start, hit.end))
        else:
            groups.setdefault((strength, locked), []).append((hit, places))
    found = ignored
    for (strength, locked), items in groups.items():
        places = [place for _, group in items for place in group]
        condition = in_places(places, directory, strength=strength, locked=locked)
        found += [_Found(condition, hit.start, hit.end) for hit, _ in items]
    return found


# ---------------------------------------------------------------- Loại nhà, tiện ích, tiện nghi

_OPTIONS = PhraseIndex(
    {
        f"{kind}:{code}": spellings
        for kind, catalog in (
            ("type", PROPERTY_TYPES),
            ("near", AMENITY_CATEGORIES),
            ("feature", FEATURES),
            ("direction", DIRECTIONS),
            ("legal", LEGAL_STATUSES),
        )
        for code, spellings in catalog.spellings().items()
    }
    | {f"group:{name}": (name,) for name in PROPERTY_GROUPS}
)
_NEAR_CUE = re.compile(
    r"\b(?:gan|sat|canh|ke|ben|cach|toi|den|ra|di bo|doi dien|quanh|tien|ngay|vao)\b"
    r"(?:\s+\w+){0,2}\s*$"
)
# "nhà" trong các từ này không phải loại nhà.
_NOT_HOUSE_AFTER = re.compile(
    r"\s*(?:ve sinh|dau tu|hang|tre|nuoc|thuoc|ga|hat|tho|may|xuong|nguyen|van hoa|minh)\b"
)
_NOT_HOUSE_BEFORE = re.compile(r"\b(?:chu|toa|can|ngoi)\s*$")
_KM = r"(\d+(?:[.,]\d+)?)\s*(km|met|m)(?![\w²])"
_LIMIT = r"(?:khong qua|duoi|toi da|trong vong|trong ban kinh|khoang|tam|chung|toi|<=|<)"
_DISTANCE_AFTER = re.compile(rf"\s*(?:{_LIMIT}\s*)*(?P<far>(?:tren|hon|it nhat)\s*)?{_KM}")
_DISTANCE_BEFORE = re.compile(rf"{_LIMIT}\s*{_KM}\s*(?:quanh|tu|den|toi|gan|cach|co)?\s*$")
_FURNISHING = re.compile(
    r"(?:(?:day du|full|cao cap|co ban|khong(?: co)?)\s+)?noi that(?:\s+(?:day du|cao cap|co ban))?"
    r"|\bnha tho\b"
)


def _km(value: str, unit: str) -> float:
    return _value(value) / (1 if unit == "km" else 1000)


def _near(low: str, code: str, start: int, end: int, strength, locked) -> _Found:
    """Khoảng cách cụ thể là bắt buộc; "gần" chung chung dùng ngưỡng của danh mục."""
    near_km = AMENITY_CATEGORIES[code].near_km
    options = {"strength": strength, "locked": locked}
    if after := _DISTANCE_AFTER.match(low, end):
        km, end = _km(after[2], after[3]), after.end()
        if after["far"]:
            strength = Strength.EXCLUDED
        elif strength is not Strength.EXCLUDED:
            strength = Strength.REQUIRED
        return _Found(Near(category=code, km=km, strength=strength, locked=locked), start, end)
    if before := _DISTANCE_BEFORE.search(low[:start]):
        km = _km(before[1], before[2])
        options["strength"] = Strength.REQUIRED
        return _Found(Near(category=code, km=km, **options), before.start(), end)
    return _Found(Near(category=code, km=near_km, **options), start, end)


def _options(text: str, low: str) -> list[_Found]:
    """Các điều kiện chọn từ danh mục."""
    found: list[_Found] = []
    types: dict[tuple, list[tuple[str, int, int]]] = {}
    groups = []
    previous = None  # (loại, vị trí cuối, mức độ) của cụm ngay trước
    for hit in _OPTIONS.find(text):
        kind, code = hit.value.split(":", 1)
        before = low[: hit.start]
        default = Strength.REQUIRED if kind in ("type", "group") else Strength.PREFERRED
        strength, locked = _strength(low, hit.start, hit.end, default)
        chained = (
            previous is not None
            and (previous[0] == kind or {previous[0], kind} <= {"near", "feature"})
            and _JOINED.fullmatch(low[previous[1] : hit.start])
            and not re.match(r"gan|cach", low[hit.start :])
        )
        if chained:
            strength, locked = previous[2]
        if kind == "near":
            has_cue = (
                _NEAR_CUE.search(before)
                or _DISTANCE_BEFORE.search(before)
                or re.match(r"gan|sat|canh|cach", low[hit.start :])
                or (chained and previous[0] == "near")
            )
            if not has_cue:
                continue
        # "khu đông sinh viên": chữ "đông" chỉ là hướng khi đi với "hướng".
        if kind == "direction" and not re.search(r"\bhuong\b", low[: hit.end]):
            continue
        if hit.value == "group:nhà" and (
            _NOT_HOUSE_AFTER.match(low, hit.end) or _NOT_HOUSE_BEFORE.search(before)
        ):
            continue
        previous = (kind, hit.end, (strength, locked))
        if strength is _IGNORED:
            found.append(_Found(None, hit.start, hit.end))
            continue
        options = {"strength": strength, "locked": locked}
        if kind == "near":
            found.append(_near(low, code, hit.start, hit.end, strength, locked))
            previous = (kind, found[-1].end, (strength, locked))
        elif kind == "feature":
            found.append(_Found(HasFeature(code=code, **options), hit.start, hit.end))
        elif kind == "direction":
            condition = OneOf(field="house_direction", codes=(code,), **options)
            found.append(_Found(condition, hit.start, hit.end))
        elif kind == "legal":
            condition = OneOf(field="legal_status", codes=(code,), **options)
            found.append(_Found(condition, hit.start, hit.end))
        elif kind == "group":
            groups.append((strength, locked, code, hit.start, hit.end))
        else:
            types.setdefault((strength, locked), []).append((code, hit.start, hit.end))

    # Tên nhóm chỉ có ý nghĩa khi người dùng không nêu loại cụ thể.
    if not any(strength is not Strength.EXCLUDED for strength, _ in types):
        specific = [g for g in groups if g[2] != "nhà"] or groups[:1]
        for strength, locked, name, start, end in specific:
            for code in PROPERTY_GROUPS[name]:
                types.setdefault((strength, locked), []).append((code, start, end))
    for (strength, locked), items in types.items():
        codes = tuple(dict.fromkeys(code for code, _, _ in items))
        condition = OneOf(field="property_type", codes=codes, strength=strength, locked=locked)
        found += [_Found(condition, start, end) for _, start, end in items]

    if match := _FURNISHING.search(low):
        option = FURNISHINGS.classify(text[match.start() : match.end()])
        if option:
            codes = ("full", "premium") if option.code == "full" else (option.code,)
            condition = OneOf(field="furnishing", codes=codes, strength=Strength.PREFERRED)
            found.append(_Found(condition, match.start(), match.end()))
    return found


# ---------------------------------------------------------------- Ghép lại

_RENT = re.compile(
    r"^(?:(?:toi|minh|em|can|tim|muon|dang|kiem|cho|hoi)\s+)*thue\b"
    r"|\b(?:can ho|chung cu|nha|nha rieng|nha pho|phong|biet thu)\s+(?:cho\s+)?thue\b"
    r"|\bgia thue\b|(?:trieu|tr)\s*/?\s*(?:mot |1 )?thang\b"
)
_BUY = re.compile(r"\b(?:mua|ban|dau tu)\b|\bty\b|\b(?:de|dang) cho thue\b")

# Từ đệm không giúp tìm toàn văn. Cụm nhiều từ được bỏ nguyên cụm, vì từng từ riêng lẻ ("điền",
# "tân") có thể thuộc một tên.
_FILLERS = re.compile(
    r"\b(?:dien tich|phong ngu|phong tam|nha ve sinh|tai chinh|ngan sach|khu vuc|can ho|chung cu"
    r"|uu tien|it nhat|toi thieu|toi da|khong qua|bat buoc|phu hop|rao ban|ban kinh|trong vong"
    r"|toi|minh|em|anh|chi|can|tim|kiem|muon|mua|xem|giup|co|o|tai|thuoc|va|hoac|hay|voi|la|thi"
    r"|ma|nhung|cac|mot|gia(?! dinh)|muc|duoi|tren|tu|den|khoang|tam|rong|wc|gan|cach|khong|phai"
    r"|nha|tin|dang|nao|duoc|nen|cung|rat|de|vao|ra|trong|ngoai|tru|tranh|lay|loai|vua|quan|phuong"
    r"|cho|ga|km)\b"
)


_ENTITY_FIELDS = {EntityKind.PROJECT: "project_id", EntityKind.STREET: "street_id"}


def _before(low: str, hit: EntityHit) -> str:
    return re.sub(
        r"\b(?:du an|duong|pho|mat tien|(?:nha )?ga(?: metro)?|metro)\s*$", "", low[: hit.start]
    )


_SAME_WARD_CUE = re.compile(r"\bcung\s+(?:phuong|khu vuc|khu)(?:\s+(?:voi|nhu))?\s*$")
_NEAR_ENTITY_CUE = re.compile(r"\b(?:gan|sat|canh|ke|ben|cach|quanh|doi dien)(?:\s+voi)?\s*$")


def _mention(low: str, hit: EntityHit) -> tuple[Mention, _Found]:
    """Quan hệ người dùng muốn với thực thể, và đoạn chữ đã dùng để biết điều đó."""
    before, start, end = _before(low, hit), hit.start, hit.end
    default, km = Strength.PREFERRED, None
    if _SAME_WARD_CUE.search(before):
        relation, default = Relation.SAME_WARD, Strength.REQUIRED
    elif hit.entity.kind is EntityKind.AMENITY or _NEAR_ENTITY_CUE.search(before):
        relation = Relation.NEAR
    else:
        relation = Relation.IN
    strength, locked = _strength(before, len(before), len(before), default)
    if strength is _IGNORED:
        strength, locked = Strength.PREFERRED, False
    if hit.entity.kind is EntityKind.AMENITY:
        if after := _DISTANCE_AFTER.match(low, end):
            km, end = _km(after[2], after[3]), after.end()
            if after["far"]:
                strength = Strength.EXCLUDED
        elif distance := _DISTANCE_BEFORE.search(before):
            km, start = _km(distance[1], distance[2]), distance.start()
        if km is not None and strength is Strength.PREFERRED:
            strength = Strength.REQUIRED
    return Mention(hit.entity, relation, strength, km, locked), _Found(None, start, end)


def _belongs_to(entity: Entity, strength: Strength) -> BelongsTo:
    """Dự án hoặc đường được gọi tên. "Gần dự án X" cũng gồm tin trong X, nên chỉ cộng điểm."""
    return BelongsTo(
        field=_ENTITY_FIELDS[entity.kind],
        ids=entity.ids,
        name=entity.name,
        strength=strength,
    )


def _aligned_fold(text: str) -> str:
    """Bỏ dấu nhưng giữ nguyên độ dài, để vị trí trên hai chuỗi trùng nhau."""
    return "".join((fold(c) or " ")[0] for c in text)


def _mask(text: str, spans: Iterable[_Found]) -> str:
    characters = list(text)
    for span in spans:
        # Dấu "|" ngăn hai vế quanh đoạn đã đọc dính vào nhau.
        characters[span.start : span.end] = "|" * (span.end - span.start)
    return "".join(characters)


def understand(
    query: str, directory: PlaceDirectory, index: EntityIndex | None = None
) -> Understanding:
    """Đọc câu hỏi thành các điều kiện, thực thể và phần chữ còn lại."""
    text = unicodedata.normalize("NFC", query)
    low = _aligned_fold(text)
    if _RENT.search(low) and not _BUY.search(low) and "thuế" not in text.lower():
        return Understanding((), "", is_rental=True)

    hits = index.find(text) if index else []
    pairs = [_mention(low, hit) for hit in hits]
    mentions = [mention for mention, _ in pairs]
    spans = [span for _, span in pairs]
    # "An Phú" trong "Masteri An Phú" không phải là địa danh, "1050" trong tên không phải là số.
    named = _mask(text, spans)
    places = _places(named, _aligned_fold(named), directory)
    masked = _mask(named, places)
    numbers = _numbers(_aligned_fold(masked))
    masked = _mask(named, [*places, *numbers])
    options = _options(masked, _aligned_fold(masked))

    found = places + numbers + options
    named_conditions = [
        _belongs_to(
            m.entity, Strength.EXCLUDED if m.strength is Strength.EXCLUDED else Strength.PREFERRED
        )
        for m in mentions
        if m.entity.kind in _ENTITY_FIELDS
    ]
    conditions = tuple(
        dict.fromkeys([*(f.condition for f in found if f.condition), *named_conditions])
    )
    # Điều kiện mong muốn không lọc, nên chữ của nó vẫn có ích cho tìm toàn văn.
    used = [f for f in found if not f.condition or f.condition.strength is not Strength.PREFERRED]
    rest = _aligned_fold(_mask(_mask(text, used), spans))
    names = [m.entity.name for m in mentions if m.strength is not Strength.EXCLUDED]
    rest = _FILLERS.sub(" ", rest) + " ".join(["", *names])
    words = [word.folded for word in split_words(rest) if len(word.folded) > 1]
    return Understanding(
        conditions,
        " ".join(dict.fromkeys(words)),
        tuple(dict.fromkeys(mentions)),
    )
