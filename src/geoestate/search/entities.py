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


class EntityIndex:
    def __init__(
        self,
        projects: Iterable[tuple[int, str]] = (),
        streets: Iterable[tuple[int, str]] = (),
        amenities: Iterable[tuple[str, str, str]] = (),
        directory: PlaceDirectory | None = None,
    ):
        """`projects`, `streets` là các cặp (mã, tên); `amenities` là (mã, nhóm, tên)."""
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
            elif category != "bus_stop" and self._is_specific(name):
                add(EntityKind.AMENITY, name, amenity_id)
        self._names = names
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
        return {name} | {
            part for part in parts if len(split_words(part)) >= 2 and not self._is_place(part)
        }

    def _is_place(self, name: str) -> bool:
        return self._directory is not None and bool(self._directory.lookup(name))

    @staticmethod
    def _is_specific(name: str) -> bool:
        """Loại các tên chung như "Trường tiểu học" hay "Công viên"."""
        words = split_words(name)
        generic = sum(
            len(split_words(name[hit.start : hit.end]))
            for hit in (
                *AMENITY_CATEGORIES.find(name),
                *FEATURES.find(name),
                *PROPERTY_TYPES.find(name),
            )
        )
        return len(words) >= 2 and len(words) > generic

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
                hits.append(EntityHit(Entity(kind, name, ids), hit.start, hit.end))
        return sorted(hits, key=lambda h: h.start)
