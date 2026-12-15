"""Thực thể có tên trong câu hỏi: dự án, đường, ga và địa điểm. Tên lấy từ cơ sở dữ liệu."""

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

import psycopg

from geoestate.domain.catalog import AMENITY_CATEGORIES, FEATURES, PROPERTY_TYPES
from geoestate.domain.places import PlaceDirectory
from geoestate.domain.text import PhraseHit, PhraseIndex, split_words
from geoestate.search.conditions import Strength, exclusion_key
from geoestate.search.wording import aligned_fold


class EntityKind(StrEnum):
    PROJECT = "project"
    STREET = "street"
    AMENITY = "amenity"


@dataclass(frozen=True)
class Entity:
    """Một tên có thể ứng với nhiều bản ghi: một con đường chạy qua nhiều phường."""

    kind: EntityKind
    name: str
    ids: tuple[int | str, ...]
    category: str | None = None  # Nhóm tiện ích, chỉ có với địa điểm

    @property
    def label(self) -> str:
        """Tên để hiển thị; tên ga trong dữ liệu thường trùng địa danh nên phải kèm chữ "ga"."""
        return f"ga {self.name}" if self.category == "metro" else self.name


class Relation(StrEnum):
    IN = "in"
    NEAR = "near"
    SAME_WARD = "same_ward"


@dataclass(frozen=True)
class Mention:
    """Điều người dùng muốn với một thực thể.

    Attributes:
        km: Khoảng cách người dùng nêu; None nghĩa là "gần" chung chung.
        locked: Có từ "bắt buộc", "phải" nên không được nới.
    """

    entity: Entity
    relation: Relation
    strength: Strength = Strength.PREFERRED
    km: float | None = None
    locked: bool = False

    @property
    def key(self) -> str:
        """Trùng `Condition.key` của điều kiện sinh ra từ thực thể này."""
        return exclusion_key(f"entity:{self.entity.label}", self.strength)


@dataclass(frozen=True)
class EntityHit:
    entity: Entity
    start: int
    end: int


_CUES = {
    EntityKind.STREET: re.compile(r"\b(?:duong|pho|mat tien|hem|truc)\s*$"),
    "metro": re.compile(r"\b(?:ga|metro|tau dien)\s*$"),
    # "nhà phố thương mại" không hỏi về địa điểm tên "Phố Thương Mại".
    EntityKind.AMENITY: re.compile(
        r"\b(?:gan|sat|canh|ke|ben|cach|toi|den|ra|quanh|doi dien|cung|va|voi|ngay|khu vuc|lan can"
        r"|o|tai|tu|hay|hoac|lan|qua|xa|giap|ne|di|lam)(?:\s+\w+){0,2}\s*$"
    ),
}
# Tên tự cho biết đó là địa điểm nào, nên không cần từ dẫn. "cho" không dấu còn là từ khác.
_SELF_EVIDENT = {
    "market": re.compile(r"chợ "),
    "hospital": re.compile(r"(?:benh vien|bv) "),
    "park": re.compile(r"cong vien "),
    "university": re.compile(r"(?:truong )?(?:dai hoc|cao dang|hoc vien|dh|cd) "),
    "school": re.compile(r"(?:truong )?(?:tieu hoc|trung hoc|mam non|mau giao|thpt|thcs|cap \d) "),
    "supermarket": re.compile(r"sieu thi |co\.?op|lotte|aeon|winmart|bach hoa xanh|mm mega|emart"),
    "mall": re.compile(
        r".*\b(?:mall|megamall|vincom|plaza|centre|center|square|aeon|lotte|parkson|gigamall|big c"
        r"|vivocity|ttt?m|trung tam (?:thuong mai|mua sam))\b"
    ),
}
# "gần công viên 2 phòng ngủ" không nói về Công viên 2, "mặt phố 4 pn" không nói về đường 4.
_COUNTED = re.compile(
    r"\s*(?:-\s*\d+\s*)?(?:phong|pn|ngu|wc|toilet|ty|ti|trieu|tr|m2|m²|met|m|tang)\b"
)
# Tiền tố chung có thể bỏ mà tên dự án vẫn rõ.
_PROJECT_PREFIX = re.compile(
    r"^(?:Căn hộ|Khu căn hộ|Khu đô thị(?: mới)?)\s+(?:Cao cấp\s+)?", re.IGNORECASE
)


_CAMPUS = re.compile(r"\s*(?:\(.*\)|[-–,]?\s*\bcơ sở\b.*)$", re.IGNORECASE)


_CITY = re.compile(r"\s+(?:Thành phố|TP\.?)\s*(?:Hồ Chí Minh|HCM)$", re.IGNORECASE)
_ABBREVIATIONS = (
    (r"^(?:Trường\s+)?Trung học phổ thông\b", ("THPT", "Trường THPT", "Trường cấp 3", "cấp 3")),
    (r"^(?:Trường\s+)?Trung học cơ sở\b", ("THCS", "Trường THCS", "Trường cấp 2", "cấp 2")),
    (r"^(?:Trường\s+)?Tiểu học\b", ("Tiểu học", "Trường cấp 1", "cấp 1")),
    (r"^(?:Trường\s+)?Đại học\b", ("ĐH", "Trường ĐH")),
    (r"^(?:Trường\s+)?Cao đẳng\b", ("CĐ", "Trường CĐ")),
    (r"^Bệnh viện\b", ("BV",)),
    (r"^Công viên\b", ("CV",)),
    (r"^ÆON\b", ("AEON",)),
)


def _amenity_spellings(name: str) -> set[str]:
    """ "Trường Đại học Văn Lang - Cơ sở 2" cũng được gọi là "Đại học Văn Lang"."""
    short = _CAMPUS.sub("", name)
    spellings = {name, short, _CITY.sub("", short)}
    return spellings | {
        re.sub(r"^Trường\s+(?=Đại học|Cao đẳng)", "", s, flags=re.I) for s in spellings
    }


def _abbreviations(name: str) -> set[str]:
    """ "Trường Trung học phổ thông Phú Nhuận" cũng được viết là "THPT Phú Nhuận"."""
    return {
        re.sub(pattern, short, name, flags=re.IGNORECASE)
        for pattern, shorts in _ABBREVIATIONS
        if re.search(pattern, name, re.IGNORECASE)
        for short in shorts
    }


class EntityIndex:
    def __init__(
        self,
        projects: Iterable[tuple[int, str]] = (),
        streets: Iterable[tuple[int, str]] = (),
        amenities: Iterable[tuple[str, str, str]] = (),
        directory: PlaceDirectory | None = None,
    ):
        """`projects`, `streets` là các cặp (mã, tên); `amenities` là (mã, nhóm, tên)."""
        amenities = list(amenities)
        self._directory = directory
        names: dict[tuple[str, str], list[tuple[str, int | str]]] = defaultdict(list)

        def add(group: str, name: str, record: int | str) -> None:
            names[group, " ".join(w.folded for w in split_words(name))].append((name, record))

        for project_id, name in projects:
            for spelling in self._project_spellings(name):
                add(EntityKind.PROJECT, spelling, project_id)
        for street_id, name in streets:
            add(EntityKind.STREET, name, street_id)
        for amenity_id, category, name in amenities:
            if category == "metro":
                add("metro", re.sub(r"^Ga\s+", "", name), amenity_id)
            elif category != "bus_stop":
                for spelling in _amenity_spellings(name):
                    if self._is_specific(category, spelling):
                        for written in {spelling} | _abbreviations(spelling):
                            add(EntityKind.AMENITY, written, amenity_id)
        self._names = names
        self._categories = {amenity_id: category for amenity_id, category, _ in amenities}
        self._indexes = {
            group: PhraseIndex(
                {
                    key: {spelling for spelling, _ in records}
                    for (owner, key), records in names.items()
                    if owner == group and key
                },
                within_clause=True,
            )
            for group in (EntityKind.PROJECT, EntityKind.AMENITY, "metro", EntityKind.STREET)
        }

    @classmethod
    def load(cls, connection: psycopg.Connection, directory: PlaceDirectory) -> "EntityIndex":
        return cls(
            connection.execute("SELECT id, name FROM projects ORDER BY id").fetchall(),
            connection.execute("SELECT id, name FROM streets ORDER BY id").fetchall(),
            connection.execute(
                "SELECT id, category, name FROM amenities WHERE name IS NOT NULL ORDER BY id"
            ).fetchall(),
            directory,
        )

    def _project_spellings(self, name: str) -> set[str]:
        """ "The Origami - Vinhomes Grand Park" cũng được gọi là "Vinhomes Grand Park"."""
        parts = {_PROJECT_PREFIX.sub("", name), *re.split(r"\s+[-–]\s+", name)}
        parts |= {re.sub(r"^The\s+", "", part) for part in parts}
        return {name} | {
            part
            for part in parts
            if (len(split_words(part)) >= 2 or self._is_brand(part)) and not self._is_place(part)
        }

    @staticmethod
    def _is_brand(word: str) -> bool:
        """Tên một từ như "SOHO", "Westgate"; từ tiếng Việt thì quá dễ trùng."""
        return word.isascii() and word.isalpha() and len(word) >= 4 and word.lower() != "home"

    def _is_place(self, name: str) -> bool:
        return self._directory is not None and bool(self._directory.lookup(name))

    @staticmethod
    def _is_specific(category: str, name: str) -> bool:
        """Loại các tên chung như "Trường tiểu học", "Công viên" hay "Cây xanh"."""
        words = split_words(name)
        if len(words) == 1:
            # Tên thương hiệu một từ: "Gigamall", "Winmart".
            return category in ("mall", "supermarket") and len(words[0].folded) >= 5
        generic = sum(
            len(split_words(name[hit.start : hit.end]))
            for hit in (
                *AMENITY_CATEGORIES.find(name),
                *FEATURES.find(name),
                *PROPERTY_TYPES.find(name),
            )
        )
        # Chữ cuối viết thường thường là mô tả: "Chợ tự phát". Tên thật thì có chữ hoa sau loại địa
        # điểm: "Bệnh viện Ung bướu".
        named = len(words) - generic
        if words and name[words[-1].start].islower():
            pattern = _SELF_EVIDENT.get(category)
            is_place = pattern is not None and pattern.match(
                name.lower() if category == "market" else aligned_fold(name)
            )
            return bool(is_place) and named >= 2 and name[words[generic].start].isupper()
        return named > 0

    def find(self, text: str) -> list[EntityHit]:
        """Các thực thể không chồng nhau, theo thứ tự xuất hiện. `text` ở dạng NFC."""
        low = aligned_fold(text)
        candidates = [
            (group, hit)
            for group, index in self._indexes.items()
            for hit in index.find(text)
            if self._is_meant(group, text, low, hit)
        ]
        # Tên dài hơn được ưu tiên: "Vincom Plus Nam Long Quận 7" chứa tên dự án "Nam Long".
        candidates.sort(key=lambda item: -len(item[1].value.split()))
        hits: list[EntityHit] = []
        for group, hit in candidates:
            if any(hit.start < h.end and h.start < hit.end for h in hits):
                continue
            kind = EntityKind.AMENITY if group == "metro" else group
            records = self._names[group, hit.value]
            ids = tuple(dict.fromkeys(record for _, record in records))
            name = text[hit.start : hit.end] if len(records) > 1 else records[0][0]
            category = self._categories.get(ids[0]) if kind is EntityKind.AMENITY else None
            hits.append(EntityHit(Entity(kind, name, ids, category), hit.start, hit.end))
        return sorted(hits, key=lambda h: h.start)

    def _is_meant(self, group: str, text: str, low: str, hit: PhraseHit) -> bool:
        """Người dùng thật sự gọi tên này, không phải chữ tình cờ trùng."""
        name, before = text[hit.start : hit.end], low[: hit.start]
        if name[-1].isdigit() and _COUNTED.match(low, hit.end):
            return False
        if group not in _CUES:
            return True
        if group == EntityKind.AMENITY:
            category = self._categories.get(self._names[group, hit.value][0][1])
            pattern = _SELF_EVIDENT.get(category)
            written = name.lower() if category == "market" else low[hit.start : hit.end]
            if pattern and pattern.match(written):
                return True
        if group == EntityKind.STREET:
            # Tên đường từ ba từ trở lên thường là tên người, đủ rõ khi đứng một mình.
            if len(split_words(name)) >= 3 and not self._is_place(name):
                return True
            # "nhà phố Bình Tân" là loại nhà và khu vực.
            if re.search(r"\bnha pho\s*$", before) and self._is_place(name):
                return False
        return _CUES[group].search(before) is not None
