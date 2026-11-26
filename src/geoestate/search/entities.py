"""Thực thể có tên trong câu hỏi: dự án, đường, ga và địa điểm. Tên lấy từ cơ sở dữ liệu."""

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

import psycopg

from geoestate.domain.catalog import AMENITY_CATEGORIES, FEATURES, PROPERTY_TYPES
from geoestate.domain.places import PlaceDirectory
from geoestate.domain.text import PhraseIndex, fold, split_words
from geoestate.search.conditions import Strength, exclusion_key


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
        r"\b(?:gan|sat|canh|ke|ben|cach|toi|den|ra|quanh|doi dien|cung|va|voi)(?:\s+\w+){0,2}\s*$"
    ),
}
# Tiền tố chung có thể bỏ mà tên dự án vẫn rõ.
_PROJECT_PREFIX = re.compile(r"^(?:Căn hộ|Khu căn hộ|Khu đô thị)\s+(?:Cao cấp\s+)?", re.IGNORECASE)


_CAMPUS = re.compile(r"\s*(?:\(.*\)|[-–,]?\s*\bcơ sở\b.*)$", re.IGNORECASE)


def _amenity_spellings(name: str) -> set[str]:
    """ "Trường Đại học Văn Lang - Cơ sở 2" cũng được gọi là "Đại học Văn Lang"."""
    short = _CAMPUS.sub("", name)
    return {name, short, re.sub(r"^Trường\s+(?=Đại học|Cao đẳng)", "", short, flags=re.I)}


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
                        add(EntityKind.AMENITY, spelling, amenity_id)
        self._names = names
        self._categories = {amenity_id: category for amenity_id, category, _ in amenities}
        self._indexes = {
            group: PhraseIndex(
                {
                    key: {spelling for spelling, _ in records}
                    for (owner, key), records in names.items()
                    if owner == group and key
                }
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
            part for part in parts if len(split_words(part)) >= 2 and not self._is_place(part)
        }

    def _is_place(self, name: str) -> bool:
        return self._directory is not None and bool(self._directory.lookup(name))

    @staticmethod
    def _is_specific(category: str, name: str) -> bool:
        """Loại các tên chung như "Trường tiểu học", "Công viên" hay "Cây xanh"."""
        words = split_words(name)
        if len(words) == 1:
            # Tên thương hiệu một từ: "Gigamall", "Winmart".
            return category in ("mall", "supermarket") and len(words[0].folded) >= 5
        if not words or name[words[-1].start].islower():
            return False
        generic = sum(
            len(split_words(name[hit.start : hit.end]))
            for hit in (
                *AMENITY_CATEGORIES.find(name),
                *FEATURES.find(name),
                *PROPERTY_TYPES.find(name),
            )
        )
        return len(words) > generic

    def find(self, text: str) -> list[EntityHit]:
        """Các thực thể không chồng nhau, theo thứ tự xuất hiện. `text` ở dạng NFC."""
        low = fold(text)
        hits: list[EntityHit] = []
        for group, index in self._indexes.items():
            kind = EntityKind.AMENITY if group == "metro" else group
            for hit in index.find(text):
                before = low[: hit.start]
                if group in _CUES and not _CUES[group].search(before):
                    # Tên đường từ ba từ trở lên thường là tên người, đủ rõ khi đứng một mình.
                    name = text[hit.start : hit.end]
                    is_clear = len(split_words(name)) >= 3 and not self._is_place(name)
                    if group != EntityKind.STREET or not is_clear:
                        continue
                if any(hit.start < h.end and h.start < hit.end for h in hits):
                    continue
                records = self._names[group, hit.value]
                ids = tuple(dict.fromkeys(record for _, record in records))
                name = text[hit.start : hit.end] if len(records) > 1 else records[0][0]
                category = self._categories.get(ids[0]) if kind is EntityKind.AMENITY else None
                hits.append(EntityHit(Entity(kind, name, ids, category), hit.start, hit.end))
        return sorted(hits, key=lambda h: h.start)
