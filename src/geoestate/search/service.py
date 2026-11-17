"""Cửa vào duy nhất của tìm kiếm."""

import logging
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum
from pathlib import Path

import psycopg

from geoestate.domain.places import PlaceDirectory
from geoestate.embedding import Embedder, EmbeddingError
from geoestate.search import retrieve
from geoestate.search.conditions import (
    Condition,
    HasFeature,
    InPlaces,
    InRange,
    Near,
    OneOf,
    Strength,
)
from geoestate.search.entities import EntityIndex, EntityKind
from geoestate.search.explain import Explanation, explain
from geoestate.search.listing import FoundListing, read_listings
from geoestate.search.rank import Weights, diversify, fuse, order
from geoestate.search.relax import relaxations
from geoestate.search.understand import Understanding, understand

logger = logging.getLogger(__name__)

ENOUGH = 5
RENTAL_MESSAGE = "Hệ thống chỉ có tin bán, chưa hỗ trợ tìm nhà cho thuê."


class Mode(StrEnum):
    TEXT = "text"
    VECTOR = "vector"
    HYBRID = "hybrid"


@dataclass(frozen=True)
class SearchResult:
    """Một tin trong kết quả. `tier` là số bước nới cần để tin xuất hiện, 0 là đúng hoàn toàn."""

    listing: FoundListing
    explanation: Explanation
    tier: int
    score: float


@dataclass(frozen=True)
class SearchResponse:
    """Kết quả tìm kiếm.

    Attributes:
        conditions: Mọi điều kiện đã dùng, gồm cả bộ lọc giao diện.
        relaxations: Điều kiện đã nới, dạng "cũ → mới"; rỗng nếu không nới.
        notes: Điều người dùng cần biết về cách hiểu câu hỏi.
        degraded: Thành phần đang tắt nên không tham gia tìm kiếm.
    """

    understanding: Understanding
    conditions: tuple[Condition, ...]
    results: tuple[SearchResult, ...]
    relaxations: tuple[str, ...]
    notes: tuple[str, ...]
    data_date: date
    degraded: tuple[str, ...] = ()


def _subject(condition: Condition) -> tuple:
    """Hai điều kiện cùng chủ đề thì mâu thuẫn hoặc thay thế nhau."""
    match condition:
        case InRange() | OneOf():
            return type(condition), condition.field
        case Near():
            return Near, condition.category
        case HasFeature():
            return HasFeature, condition.code
    return (type(condition),)


def with_filters(
    conditions: Sequence[Condition], filters: Sequence[Condition]
) -> tuple[Condition, ...]:
    """Bộ lọc giao diện thay điều kiện cùng chủ đề trong câu hỏi, và không bao giờ bị nới."""
    replaced = {_subject(c) for c in filters}
    kept = [c for c in conditions if _subject(c) not in replaced]
    return (*kept, *(replace(c, locked=True) for c in filters))


class SearchService:
    def __init__(
        self,
        connection: psycopg.Connection,
        embedder: Embedder,
        directory: PlaceDirectory,
        weights: Weights | None = None,
    ):
        self._connection = connection
        self._embedder = embedder
        self._directory = directory
        self._entities = EntityIndex.load(connection, directory)
        self._weights = weights or Weights()
        self.data_date, self._embedding_model = connection.execute(
            "SELECT data_date, embedding_model FROM build_info"
        ).fetchone()

    def understand(self, query: str) -> Understanding:
        return understand(query, self._directory, self._entities)

    def search(
        self,
        query: str,
        filters: Sequence[Condition] = (),
        limit: int = 10,
        mode: Mode = Mode.HYBRID,
    ) -> SearchResponse:
        understanding = self.understand(query)
        conditions = with_filters(understanding.conditions, filters)
        if understanding.is_rental:
            return SearchResponse(
                understanding, conditions, (), (), (RENTAL_MESSAGE,), self.data_date
            )

        vector, degraded = None, ()
        if mode is not Mode.TEXT:
            vector = self._embed(query)
            degraded = () if vector else ("embedding",)
        words = "" if mode is Mode.VECTOR else understanding.text

        found: list[tuple[FoundListing, tuple[int, float]]] = []
        steps: list[str] = []
        levels = [conditions, *relaxations(conditions, self._directory)]
        for tier, level in enumerate(levels):
            if tier and len(found) >= ENOUGH:
                break
            if tier:
                steps += self._changes(levels[tier - 1], level)
            seen = {listing.id for listing, _ in found}
            ranked = self._ranked(level, words, vector, conditions)
            found += [(item, (tier, score)) for item, score in ranked if item.id not in seen]

        asks_one_entity = (
            len(understanding.entities) == 1
            and understanding.entities[0].kind is not EntityKind.AMENITY
        )
        if not asks_one_entity:
            found = diversify(found)
        results = tuple(
            SearchResult(listing, explain(listing, conditions), tier, score)
            for listing, (tier, score) in found[:limit]
        )
        return SearchResponse(
            understanding,
            conditions,
            results,
            tuple(steps),
            self._notes(understanding),
            self.data_date,
            degraded,
        )

    def _ranked(self, level, words, vector, conditions) -> list[tuple[FoundListing, float]]:
        branches = [
            retrieve.by_text(self._connection, words, level),
            retrieve.by_vector(self._connection, vector, level) if vector else [],
        ]
        if not any(branches):
            branches = [retrieve.by_date(self._connection, level)]
        fused = fuse(branches, self._weights.rrf)
        listings = read_listings(self._connection, list(fused))
        # Chấm theo điều kiện gốc, để tin được nới ít đứng trước tin được nới nhiều.
        return order(fused, listings, conditions, self._weights)

    def _embed(self, query: str) -> list[float] | None:
        if self._embedding_model != self._embedder.model:
            logger.warning(
                "Dữ liệu dùng model %s, cấu hình dùng %s; bỏ nhánh vector",
                self._embedding_model,
                self._embedder.model,
            )
            return None
        try:
            return self._embedder.embed([unicodedata.normalize("NFC", query)])[0]
        except EmbeddingError as error:
            logger.warning("Bỏ nhánh vector: %s", error)
            return None

    @staticmethod
    def _changes(before: Sequence[Condition], after: Sequence[Condition]) -> list[str]:
        return [
            "Mở rộng khu vực sang các phường có chung quận cũ"
            if isinstance(new, InPlaces)
            else f"{old.label} → {new.label}"
            for old, new in zip(before, after, strict=True)
            if old != new
        ]

    @staticmethod
    def _notes(understanding: Understanding) -> tuple[str, ...]:
        notes = [
            f"Tên khu vực có thể chỉ nhiều nơi, đã tìm tất cả: {', '.join(condition.names)}"
            for condition in understanding.conditions
            if isinstance(condition, InPlaces)
            and condition.strength is not Strength.EXCLUDED
            and _has_shared_name(condition.names)
        ]
        notes += [
            f"Chưa tính được khoảng cách tới {entity.name}; kết quả chỉ dựa vào chữ trong tin"
            for entity in understanding.entities
            if entity.kind is EntityKind.AMENITY
        ]
        return tuple(notes)


def _has_shared_name(names: Sequence[str]) -> bool:
    """ "Phường Bình Thạnh" và "Quận Bình Thạnh cũ" là cùng một tên ở hai cấp."""
    bare = [
        name.split(" (")[0]
        .removesuffix(" cũ")
        .removeprefix("Thành phố ")
        .removeprefix("Phường ")
        .removeprefix("Quận ")
        .removeprefix("Huyện ")
        .removeprefix("Xã ")
        for name in names
    ]
    return len(set(bare)) < len(bare)


def open_service(connection: psycopg.Connection, embedder: Embedder, data_dir: Path, **options):
    """`SearchService` với danh sách phường trong `data_dir`."""
    directory = PlaceDirectory.load(data_dir / "reference" / "hcmc_wards.json")
    return SearchService(connection, embedder, directory, **options)
