"""Hiểu câu hỏi tiếng Việt bằng luật và từ điển, không dùng LLM."""

import re
import unicodedata
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, replace
from itertools import takewhile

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
from geoestate.domain.text import PhraseIndex, split_words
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
from geoestate.search.doubt import Wish, unsure
from geoestate.search.entities import (
    Entity,
    EntityHit,
    EntityIndex,
    EntityKind,
    Mention,
    Relation,
)
from geoestate.search.wording import DISLIKE, accent_common_words, aligned_fold, standardize


@dataclass(frozen=True)
class Understanding:
    """Cách hệ thống hiểu câu hỏi.

    Attributes:
        mentions: Dự án, đường, địa điểm được gọi tên.
        text: Phần chữ còn lại sau khi bỏ điều kiện lọc và từ đệm, dùng cho tìm toàn văn.
        is_rental: Người dùng hỏi thuê nhà, hệ thống không hỗ trợ.
        unsure: Cụm chữ của người dùng không rõ là muốn hay từ chối, nên không được dùng.
    """

    conditions: tuple[Condition, ...]
    text: str
    mentions: tuple[Mention, ...] = ()
    is_rental: bool = False
    unsure: tuple[str, ...] = ()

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
    r"(?:\b(?:khong|ko|tru|ngoai|ngoai tru|loai tru|dung|chang)"
    rf"|(?<!khong )(?<!chang )(?<!{DISLIKE}){DISLIKE}+)"
    r"(?:\s+(?:lay|muon|phai|thich|thuoc|o|gan|sat|canh|co|nam|la|mua|tim|chon|xem|khu|khu vuc"
    r"|cac|loai|can|nha|du an|trong|ben trong|dinh|dinh toi|ung|ua|ham|me|khoai|nhan|chiu"
    r"|gioi thieu"
    r"|goi y|dua|hien|ke|ben|ke ben|ngay|cai|may|nhung|mang|quan tam|quan tam den|tinh|bao gom"
    r"|gom|ra|bat ky|dong vao|he|bao gio|gi|noi|canh|ve|chon|hop|hop voi|nhu cau|co nhu cau"
    r"|hung thu(?: voi)?|voi|qua(?=\s+(?:gan|sat)|\s*$)"
    r"|(?:dua|gui|cho|gioi thieu|goi y)\s+(?:minh|em|toi|tui)))*\s*$"
)
# "loại nhà mặt phố ra", "biệt thự thì thôi", "shophouse không lấy".
_DROP_BEFORE = re.compile(r"\b(?:loai|gach|bo)\s*$")
_DROP_AFTER = re.compile(r"\s*(?:ra|di)\b")
_CLAUSE_END = (
    r"(?:\s+(?:nhe|nha|a|dau|nua|luon|(?:giup|gium|dum)(?:\s+(?:minh|em|toi|tui))?))*"
    r"\s*(?:$|[,.;|]|(?=\s(?:vi|do|tai|nhung)\b))"
)
_WHO = r"(?:(?:vo chong|ca nha|nha|ben|gia dinh)\s+)?(?:minh|em|toi|tui|anh|chi|vo chong|gia dinh)"
_REFUSED_VERB = (
    r"(?:lay|mua|thich|nhan|xem|chiu|ham|muon|o|chon|tinh|xet|hop|kham|khoai|me|ung|ua|dam"
    r"|gioi thieu|can xem)(?:\s+(?:toi|den|duoc|noi|quen))?"
)
# Lời từ chối đứng sau: "chung cư thì mình không xem", "gần chợ quá thì thôi". Phải hết vế, để
# "không được thì 5 tỷ" hay "không thích biệt thự" không bị tính cho cụm đứng trước.
_EXCLUDE_AFTER = re.compile(
    r"(?P<reason>(?:\s+\w+){0,2}\s+(?:qua|lam))?(?:"
    rf"\s*(?:thi|la)\s+(?:{_WHO}\s+)?(?:xin\s+)?(?:(?:thoi|chay|{DISLIKE}+)(?!\w)"
    rf"|(?:mien|bo|loai){_CLAUSE_END})"
    rf"|\s*thi\s+(?:{_WHO}\s+)?(?:khong|ko|dung)(?:\s+duoc)?{_CLAUSE_END}"
    rf"|\s*(?:(?:thi|la)\s+)?(?:{_WHO}\s+)?(?:o\s+)?(?:khong|ko|chang|{DISLIKE}+)"
    rf"\s+(?:{_REFUSED_VERB}|quen){_CLAUSE_END}"
    rf"|\s*(?:(?:thi|la)\s+)?(?:cho\s+)?(?:{_WHO}\s+)?(?:xin\s+)?"
    rf"(?:{DISLIKE}+|loai|xin (?:kieu|mien)){_CLAUSE_END})"
)
# Với loại nhà và khu vực, "không cần", "không quan tâm" là từ chối; với tiện ích thì là sao cũng
# được.
_UNWANTED_AFTER = re.compile(
    rf"\s*(?:thi\s+)?(?:{_WHO}\s+)?(?:khong|ko)\s+(?:can|quan tam|co nhu cau){_CLAUSE_END}"
)
_AND = re.compile(r"\s*(?:/|&|va|hoac|hay|voi)\s*(?:(?:gan|sat|canh|o|khu)\s+)?")
_IRRELEVANT = re.compile(
    r"\bkhong\s+(?:can|nhat thiet|quan trong|yeu cau|bat buoc|doi hoi)"
    r"(?:\s+(?:phai|co|gan|o|la))*\s*$"
)
_IRRELEVANT_AFTER = re.compile(
    rf"\s*(?:(?:hay|hoac)\s+khong\b(?!\s+(?:gan|co|o)\b)"
    rf"|(?:thi\s+)?(?:{_WHO}\s+)?(?:khong|ko)\s+(?:can|quan trong|quan tam|bat buoc|can thiet"
    rf"|sao){_CLAUSE_END}"
    r"|(?:thi\s+)?sao cung duoc)"
)
_PREFER = re.compile(r"\b(?:uu tien|neu duoc|mong muon|cang)\b[^,.;]*$")
_MUST = re.compile(r"(?<!khong )\b(?:phai|bat buoc|nhat dinh)\b[^,.;]*$")
_MUST_AFTER = re.compile(r"^[^,.;]{0,12}\bbat buoc\b")
_JOINED = re.compile(r"\s*(?:,|/|&|va|hoac|hay|voi)?\s*")
# "xa chợ" là không muốn gần chợ; "không quá xa chợ" thì ngược lại.
_FAR = re.compile(
    r"(?P<negated>\b(?:khong|ko|dung|chang)\s+(?:(?:qua|o|cach|lam|muon|nen|duoc)\s+)*)?"
    r"\bxa(?:\s+(?:cac|khu|khu vuc|cai|may|nhung|han|hen|khoi|tam))*\s*$"
)

_IGNORED = object()


def _strength(low: str, start: int, end: int, default: Strength):
    """Mức độ của đoạn `low[start:end]`; `_IGNORED` nếu người dùng nói không cần."""
    before = low[:start]
    if default is Strength.REQUIRED and _UNWANTED_AFTER.match(low, end):
        return Strength.EXCLUDED, False
    if _IRRELEVANT.search(before) or _IRRELEVANT_AFTER.match(low, end):
        return _IGNORED, False
    is_dropped = _DROP_BEFORE.search(before) and _DROP_AFTER.match(low, end)
    if is_dropped or _EXCLUDE.search(before) or _EXCLUDE_AFTER.match(low, end):
        return Strength.EXCLUDED, False
    if _MUST.search(before) or _MUST_AFTER.search(low[end:]):
        return Strength.REQUIRED, True
    if _PREFER.search(before):
        return Strength.PREFERRED, False
    return default, False


def _is_refused(low: str, spans: Iterable[tuple[int, int]]) -> bool:
    """Cụm đầu có bị từ chối bởi lời đứng sau nó, hoặc sau các cụm nối với nó bằng "và", "hay"."""
    previous = None
    for start, end in spans:
        if previous is not None and not _AND.fullmatch(low[previous:start]):
            return False
        if _EXCLUDE_AFTER.match(low, end):
            return True
        previous = end
    return False


def _is_far(before: str) -> bool:
    match = _FAR.search(before)
    return match is not None and not match["negated"]


# ---------------------------------------------------------------- Số: giá, diện tích, số phòng

_NUMBER = r"(?<![\w.,])(?P<{0}>\d+(?:[.,]\d+)?)"
_UPPER = (
    r"khong vuot qua|khong vuot|khong qua|khong hon|khong toi|khong den|toi da|duoi|it hon|nho hon"
    r"|thap hon|re hon|chua toi|chua den|nhieu nhat|cao nhat|cung lam|max|<=|<"
    r"|(?:khong|dung)\s+(?:cao|lon|nhieu) hon"
)
_LOWER = r"khong duoi|it nhat|toi thieu|thap nhat|tren|tu|hon|lon hon|cao hon|min|>=|>"
_ABOUT = r"tren duoi|loanh quanh|khoang|tam|xap xi|quanh|gan|chung|co|do|~"
_FILLER = r"(?:\s+(?:gia|muc|la|khoang|tam|co|den|chung))*"
_UPPER_AFTER = (
    r"tro xuong|do lai|tro lai|do xuong|quay dau|do ve|la cung|la toi da|la cao nhat|la het(?: co)?"
)
_LOWER_AFTER = r"tro len|do len"
# "mình có 6 tỷ", "ngân sách 3500 triệu": số tiền có trong tay là mức tối đa.
_BUDGET = re.compile(
    r"(?:\b(?:ngan sach|tai chinh|kinh phi|von|trong tay|trong tay co|cam|gom duoc|de danh duoc)"
    r"|\b(?:minh|toi|em|anh|vo chong|ca nha|gia dinh)(?:\s+(?:minh|em|toi|dang|chi|hien|tre))*\s+co"
    r")(?:\s+(?:minh|em|toi|la|co|duoc|chi|san|dang|von))*\s*:?\s*$"
)

_PRICE_UNIT = r"(?P<{0}>ty|ti|trieu|tr)(?=\b|\d)(?!\s*/)"
_AREA_UNIT = r"(?P<{0}>m2|m²|met vuong|m vuong|mvuong|mv|met|m)(?![\w²])"
_COUNT_UNITS = {
    "bedrooms": r"(?P<{0}>phong ngu|pn|ngu"
    r"|phong(?!\s*(?:tam|khach|ve sinh|gym|kham|tro|tap)))(?!\w)",
    "bathrooms": r"(?P<{0}>phong tam|phong ve sinh|nha ve sinh|ve sinh|wc|toilet|nvs)(?!\w)",
    "floors": r"(?P<{0}>tang)(?!\w)",
}


@dataclass(frozen=True)
class _Range:
    low: float | None
    high: float | None
    about: float | None  # Số đứng một mình hoặc sau "khoảng"
    start: int
    end: int


def _ranges(low: str, unit: str, has_tail: bool = False) -> Iterator[_Range]:
    """Các khoảng số mang đơn vị `unit`: "từ 3 đến 5 tỷ", "dưới 4 tỷ", "70m2 trở lên"."""
    tail = _PRICE_TAIL if has_tail else ""
    between = re.compile(
        rf"(?:\b(?:{_LOWER}|{_ABOUT})\s*)?{_NUMBER.format('n1')}\s*(?:{unit.format('u1')}{tail.format('1')})?"
        rf"\s*(?:den|toi|-|–|hoac|hay)\s*{_NUMBER.format('n2')}\s*{unit.format('u2')}{tail.format('2')}"
    )
    single = re.compile(
        rf"(?:(?P<upper>(?<!\w)(?:{_UPPER}))|(?P<about>(?<!\w)(?:{_ABOUT}))"
        rf"|(?P<lower>(?<!\w)(?:{_LOWER})))?{_FILLER}\s*{_NUMBER.format('n')}\s*{unit.format('u')}{tail.format('')}"
        rf"(?:\s*(?:(?P<upper_after>{_UPPER_AFTER})|(?P<lower_after>{_LOWER_AFTER}))\b)?"
    )
    taken = []
    for match in between.finditer(low):
        first, second = _value(match["n1"]), _value(match["n2"])
        first_unit = match["u1"] or match["u2"]
        a, b = _scale(first, first_unit), _scale(second, match["u2"])
        if has_tail:
            a, b = a + _price_tail(match, "1"), b + _price_tail(match, "2")
        if a > b:  # "800 - 1,2 tỷ"
            a = _scale(first, "trieu")
        if a <= b:
            taken.append(range(match.start(), match.end()))
            yield _Range(a, b, None, match.start(), match.end())
    for match in single.finditer(low):
        if any(match.start("n") in span for span in taken):
            continue
        value = _scale(_value(match["n"]), match["u"])
        if has_tail:
            value += _price_tail(match)
        span = (match.start(), match.end())
        if match["upper"] or match["upper_after"]:
            yield _Range(None, value, None, *span)
        elif (match["lower"] or match["lower_after"]) and not match["about"]:
            yield _Range(value, None, None, *span)
        elif has_tail and not match["about"] and _BUDGET.search(low[: match.start("n")]):
            yield _Range(None, value, None, *span)
        else:
            yield _Range(None, None, value, *span)


# "5 tỷ 2", "5 tỷ 200 triệu", "5 tỷ rưỡi". Số lẻ chỉ nhận khi sau đó không phải là đơn vị khác.
_PRICE_TAIL = (
    r"(?:\s*(?P<half{0}>ruoi)\b|\s*(?P<million{0}>\d{{1,3}})\s*(?:trieu|tr)\b"
    r"|\s*(?P<tenth{0}>\d{{1,3}})(?=\s*(?:$|[,.;|–-]|(?:tro|do|o|tai|gan|co|den|toi|hoac|hay|quan"
    r"|la|thoi|quay|cho|khu)\b)))?"
)


def _price_tail(match: re.Match, part: str = "") -> float:
    if match[f"u{part}"] not in ("ty", "ti"):
        return 0.0
    if match[f"half{part}"]:
        return 0.5
    if million := match[f"million{part}"]:
        return int(million) / 1000
    if tenth := match[f"tenth{part}"]:
        return int(tenth) / 10 ** len(tenth)
    return 0.0


# "80m" là diện tích, trừ khi đang nói về quãng đường, bề ngang hay bề rộng đường.
_LENGTH_BEFORE = re.compile(
    r"\b(?:cach|gan|ban kinh|trong vong|di bo|quanh|xa|xa nhat)\b[^,.;|]*$"
    r"|\b(?:hem|duong|lo gioi|ngang|dai|rong|mat tien)\s*$|x\s*$"
)
_LENGTH_AFTER = re.compile(r"\s*(?:x\b|toi|den|la toi|ra\b|quanh|tu\s+(?!\d))")


def _is_area(low: str, found: _Range) -> bool:
    if re.search(r"(?:m2|m²|vuong|mv)\b", low[found.start : found.end]):
        return True
    value = found.about or found.low or found.high
    return (
        15 <= value <= 1000
        and not _LENGTH_BEFORE.search(low[: found.start])
        and not _LENGTH_AFTER.match(low, found.end)
    )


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
    found = []
    units = {"price_billion": _PRICE_UNIT, "area_m2": _AREA_UNIT, **_COUNT_UNITS}
    for field, unit in units.items():
        ranges = list(_ranges(low, unit, has_tail=field == "price_billion"))
        if field == "area_m2":
            ranges = [r for r in ranges if _is_area(low, r)]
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
    resolved = _resolve(low, directory.find(text))
    for number, (hit, places) in enumerate(resolved):
        strength, locked = _strength(low, hit.start, hit.end, Strength.REQUIRED)
        if _is_refused(low, ((h.start, h.end) for h, _ in resolved[number:])):
            strength, locked = Strength.EXCLUDED, False
        elif previous and _JOINED.fullmatch(low[previous[0].end : hit.start]):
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
    | {"front": ("mặt tiền", "mặt phố", "mặt đường")}
    # Cách người mua nói. Không đưa vào danh mục vì danh mục còn dùng để đọc tin.
    | {
        "feature:playground": (
            *FEATURES.spellings()["playground"],
            "sân chơi",
            "chỗ chơi cho trẻ",
            "chỗ cho trẻ em chơi",
            "chỗ cho trẻ chơi",
        ),
    },
    within_clause=True,
)
_NEAR_CUE = re.compile(
    r"\b(?:gan|sat|canh|ke|ben|cach|toi|den|ra|di bo|doi dien|quanh|tien|ngay|vao"
    r"|lan can|khu vuc|xa)\b"
    rf"(?:\s+\w+){{0,2}}\s*$|{DISLIKE}\s*$"
)
# "nhà" trong các từ này không phải loại nhà.
_NOT_HOUSE_AFTER = re.compile(
    r"\s*(?:ve sinh|dau tu|hang|tre|nuoc|thuoc|ga|hat|tho|may|xuong|nguyen can|van hoa|minh)\b"
)
_NOT_HOUSE_BEFORE = re.compile(r"\b(?:chu|toa)\s*$")
_KM = r"(\d+(?:[.,]\d+)?)\s*(km|met|m)(?![\w²])"
_LIMIT = (
    r"(?:khong qua|khong vuot qua|khong hon|it hon|chua toi|chua den|duoi|toi da|trong vong"
    r"|trong ban kinh|ban kinh|pham vi|xa nhat|nhieu nhat|cach|do lai|tro lai|do ve|khoang|tam"
    r"|chung|co|toi|chi|la|<=|<)"
)
# Sau dấu phẩy phải có chữ cho thấy vẫn đang nói về khoảng cách.
_NEXT_CLAUSE = rf"(?:,\s*(?=(?:xa nhat|cach|trong vong|trong ban kinh)|{_LIMIT}\s*[\d.,]+\s*km))?"
_DISTANCE_AFTER = re.compile(
    rf"\s*{_NEXT_CLAUSE}(?:{_LIMIT}\s*)*(?P<far>(?:tren|hon|it nhat)\s*)?{_KM}"
)
_DISTANCE_BEFORE = re.compile(
    rf"{_LIMIT}\s*{_KM}\s*(?:(?:do lai|tro lai|la|di bo|tinh|ke|xung)\s*)*"
    r"(?:quanh|tu|den|toi|gan|cach|co)?\s*$"
)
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
    hits = list(_OPTIONS.find(text))
    for number, hit in enumerate(hits):
        kind, _, code = hit.value.partition(":")
        before = low[: hit.start]
        default = Strength.REQUIRED if kind in ("type", "group") else Strength.PREFERRED
        strength, locked = _strength(low, hit.start, hit.end, default)
        chained = (
            previous is not None
            and (previous[0] == kind or {previous[0], kind} <= {"near", "feature"})
            and _JOINED.fullmatch(low[previous[1] : hit.start])
            and not re.match(r"gan|cach", low[hit.start :])
        )
        same_kind = takewhile(
            lambda h, prefix=f"{kind}:": h.value.startswith(prefix), hits[number:]
        )
        if _is_refused(low, ((h.start, h.end) for h in same_kind)):
            strength, locked = Strength.EXCLUDED, False
        elif chained:
            strength, locked = previous[2]
        if kind == "near" and strength is not _IGNORED and _is_far(before):
            strength, locked = Strength.EXCLUDED, False
        if kind == "near":
            has_cue = (
                _NEAR_CUE.search(before)
                or _DISTANCE_BEFORE.search(before)
                or re.match(r"gan|sat|canh|cach", low[hit.start :])
                or (chained and previous[0] == "near")
            )
            if not has_cue:
                continue
        if kind == "front":
            # "đừng mặt tiền" là loại nhà mặt phố, còn "2 mặt tiền" chỉ là lời tả.
            if strength is not Strength.EXCLUDED:
                continue
            kind, code = "type", "street_house"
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


_NOUNS = r"(?:du an|khu do thi|khu dan cu|khu vuc|khu|toa nha|toa|chung cu|can ho|cu xa)"


def _before(low: str, hit: EntityHit) -> str:
    return re.sub(
        r"\b(?:du an|duong|pho|mat tien|(?:nha )?ga(?: metro)?|metro)\s*$", "", low[: hit.start]
    )


_SAME_WARD_CUE = re.compile(
    rf"\b(?:(?:cung|chung)\s+(?:mot\s+)?(?:phuong|khu vuc|khu|xa)(?:\s+(?:voi|nhu|cua))?"
    rf"|(?:trong\s+)?phuong\s+(?:cua|co|voi))(?:\s+{_NOUNS})*\s*$"
)
_NEAR_ENTITY_CUE = re.compile(
    r"\b(?:gan|sat|canh|ke|ben|cach|quanh|doi dien|lan can|giap|xa|nhin sang"
    r"|sau lung|phia sau|hang xom)"
    rf"(?:\s+(?:voi|cua|ben|canh|vach|ca|ngay|{_NOUNS}))*\s*$"
)
# "mình đang ở X, muốn mua thêm gần đây": X chỉ là mốc để tìm quanh đó.
_LIVES_AT = re.compile(rf"\b(?:o|tai|thue|lam|hoc|lam viec)(?:\s+(?:o|tai|ben|{_NOUNS}))*\s*$")
_NEAR_THERE = re.compile(
    r"[^.;]*\b(?:gan|quanh|lan can|sat|ke|canh)\s+(?:day|do|ben|khu nay|khu do|cho nay|cho do)\b"
)


def _mention(low: str, hit: EntityHit) -> tuple[Mention, _Found]:
    """Quan hệ người dùng muốn với thực thể, và đoạn chữ đã dùng để biết điều đó."""
    before, start, end = _before(low, hit), hit.start, hit.end
    is_amenity = hit.entity.kind is EntityKind.AMENITY
    if hit.entity.category == "metro":
        start = len(before)  # Chữ "ga metro" thuộc về tên ga, không phải một mong muốn riêng.
    default, km = Strength.PREFERRED, None
    if _SAME_WARD_CUE.search(before):
        relation, default = Relation.SAME_WARD, Strength.REQUIRED
    elif (
        is_amenity
        or _NEAR_ENTITY_CUE.search(before)
        or (_LIVES_AT.search(before) and _NEAR_THERE.match(low, end))
    ):
        relation = Relation.NEAR
    else:
        relation = Relation.IN
    # Bỏ "dự án", "ga"... để từ phủ định đứng ngay trước tên.
    context = before + " " + low[end:]
    strength, locked = _strength(context, len(before), len(before) + 1, default)
    if strength is _IGNORED:
        strength, locked = Strength.PREFERRED, False
    elif relation is Relation.NEAR and _is_far(before):
        strength, locked = Strength.EXCLUDED, False
    if is_amenity:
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


def _mask(text: str, spans: Iterable[_Found | Wish]) -> str:
    characters = list(text)
    for span in spans:
        # Dấu "|" ngăn hai vế quanh đoạn đã đọc dính vào nhau.
        characters[span.start : span.end] = "|" * (span.end - span.start)
    return "".join(characters)


def understand(
    query: str, directory: PlaceDirectory, index: EntityIndex | None = None
) -> Understanding:
    """Đọc câu hỏi thành các điều kiện, thực thể và phần chữ còn lại.

    Cụm nào có thể đang bị từ chối mà không chắc thì được che đi rồi đọc lại, để hiểu nhầm nhẹ nhất
    là thiếu một điều kiện chứ không phải làm ngược ý.
    """
    original = unicodedata.normalize("NFC", query)
    understanding, doubtful = _read(original, directory, index)
    if not doubtful:
        return understanding
    understanding, _ = _read(_mask(original, doubtful), directory, index)
    names = [_name(original, w) for w in sorted(doubtful, key=lambda w: w.start)]
    return replace(understanding, unsure=tuple(dict.fromkeys(names)))


def _name(original: str, wish: Wish) -> str:
    """Tên để báo lại; ghép với "muốn" hay "không" thì thành câu mà hệ thống đọc được."""
    words = original[wish.start : wish.end].strip()
    has_cue = re.match(r"(?:gan|sat|canh|cach)\b", aligned_fold(words))
    return f"gần {words}" if wish.is_near and not has_cue else words


def _read(
    original: str, directory: PlaceDirectory, index: EntityIndex | None
) -> tuple[Understanding, list[Wish]]:
    text = standardize(original)
    low = aligned_fold(text)
    if _RENT.search(low) and not _BUY.search(low) and "thuế" not in original.lower():
        return Understanding((), "", is_rental=True), []

    hits = index.find(original) if index else []
    pairs = [_mention(low, hit) for hit in hits]
    mentions = [mention for mention, _ in pairs]
    spans = [span for _, span in pairs]
    # "An Phú" trong "Masteri An Phú" không phải là địa danh, "1050" trong tên không phải là số.
    named = _mask(text, spans)
    places = _places(named, aligned_fold(named), directory)
    masked = _mask(named, places)
    numbers = _numbers(aligned_fold(masked))
    masked = _mask(named, [*places, *numbers])
    if original.isascii():
        masked = accent_common_words(masked)
    options = _options(masked, aligned_fold(masked))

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
    rest = aligned_fold(_mask(_mask(text, used), spans))
    names = [m.entity.name for m in mentions if m.strength is not Strength.EXCLUDED]
    rest = _FILLERS.sub(" ", rest) + " ".join(["", *names])
    words = [word.folded for word in split_words(rest) if len(word.folded) > 1]
    understanding = Understanding(
        conditions,
        " ".join(dict.fromkeys(words)),
        tuple(dict.fromkeys(mentions)),
    )
    wishes = [_wish(f) for f in places + options if not _is_any_house(low, f)]
    wishes += [
        Wish(
            hit.start,
            hit.end,
            is_excluded=m.strength is Strength.EXCLUDED,
            is_near=m.relation is Relation.NEAR,
        )
        for hit, m in zip(hits, mentions, strict=True)
    ]
    # Số không bị nghi ngờ, và "không quá 4 tỷ" không phải lời từ chối.
    blank = _mask(text, numbers).replace("|", " ")
    return understanding, unsure(blank, list(dict.fromkeys(wishes)))


def _is_any_house(low: str, found: _Found) -> bool:
    return low[found.start : found.end].strip() == "nha"


def _wish(found: _Found) -> Wish:
    condition = found.condition
    return Wish(
        found.start,
        found.end,
        is_excluded=condition is not None and condition.strength is Strength.EXCLUDED,
        is_type=isinstance(condition, OneOf) and condition.field == "property_type",
        is_near=isinstance(condition, Near),
        is_ignored=condition is None,
    )
