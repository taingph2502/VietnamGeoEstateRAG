"""Cửa vào duy nhất của tìm kiếm."""

import logging
import unicodedata
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum
from pathlib import Path

import neo4j
import psycopg

from geoestate.domain.places import PlaceDirectory
from geoestate.embedding import Embedder, EmbeddingError
from geoestate.search import retrieve
from geoestate.search.conditions import (
    BelongsTo,
    Condition,
    InPlaces,
    Strength,
)
from geoestate.search.detail import ListingDetail, read_details
from geoestate.search.entities import EntityIndex, EntityKind, Relation
from geoestate.search.explain import Explanation, explain
from geoestate.search.graph import GraphError, GraphSearch, Linked, ranking
from geoestate.search.listing import FoundListing, read_listings
from geoestate.search.rank import Weights, diversify, fuse, order
from geoestate.search.related import GraphPicture, RelatedListings, draw, find_related
from geoestate.search.relax import relaxations
from geoestate.search.understand import Understanding, understand

logger = logging.getLogger(__name__)

ENOUGH = 5
RENTAL_MESSAGE = "Hệ thống chỉ có tin bán, chưa hỗ trợ tìm nhà cho thuê."


class Mode(StrEnum):
    TEXT = "text"
    VECTOR = "vector"
    HYBRID = "hybrid"
    HYBRID_GRAPH = "hybrid_graph"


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


def with_filters(
    conditions: Sequence[Condition], filters: Sequence[Condition]
) -> tuple[Condition, ...]:
    """Bộ lọc giao diện thay điều kiện cùng chủ đề trong câu hỏi, và không bao giờ bị nới."""
    replaced = {c.subject for c in filters}
    kept = [c for c in conditions if c.subject not in replaced]
    return (*kept, *(replace(c, locked=True) for c in filters))


class SearchService:
    def __init__(
        self,
        connection: psycopg.Connection,
        embedder: Embedder,
        directory: PlaceDirectory,
        weights: Weights | None = None,
        graph: GraphSearch | None = None,
        entities: EntityIndex | None = None,
    ):
        """`entities` dùng lại chỉ mục tên đã đọc từ cùng bản dữ liệu."""
        self._connection = connection
        self._embedder = embedder
        self._graph = graph
        self._directory = directory
        self._entities = entities or EntityIndex.load(connection, directory)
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
        mode: Mode = Mode.HYBRID_GRAPH,
        removed: Collection[str] = (),
    ) -> SearchResponse:
        """`removed` là `key` của các điều kiện người dùng đã bỏ khỏi cách hiểu câu hỏi."""
        understanding = self.understand(query).without(removed)
        conditions = with_filters(understanding.conditions, filters)
        if understanding.is_rental:
            return SearchResponse(
                understanding, conditions, (), (), (RENTAL_MESSAGE,), self.data_date
            )

        vector, linked, degraded = None, None, []
        if mode is not Mode.TEXT and query.strip():
            vector = self._embed(query)
            if vector is None:
                degraded.append("embedding")
        if mode is Mode.HYBRID_GRAPH and understanding.mentions:
            linked = self._linked(understanding)
            if linked is None:
                degraded.append("graph")
            else:
                conditions = _with_links(conditions, linked)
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
            ranked = self._ranked(level, words, vector, linked, conditions)
            found += [(item, (tier, score)) for item, score in ranked if item.id not in seen]

        wanted = [m for m in understanding.mentions if m.strength is not Strength.EXCLUDED]
        asks_one_entity = (
            len(wanted) == 1
            and wanted[0].entity.kind is not EntityKind.AMENITY
            and wanted[0].relation is Relation.IN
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
            self._notes(understanding, has_links=linked is not None),
            self.data_date,
            tuple(degraded),
        )

    def details(self, ids: Sequence[int]) -> dict[int, ListingDetail]:
        """Chi tiết của các tin có thật; mã lạ và tin đăng lại bị bỏ qua."""
        return read_details(self._connection, ids)

    def related(self, listing_id: int, limit: int = 6) -> RelatedListings:
        """Tin liên quan theo đồ thị; `degraded` nói rõ khi Neo4j đang tắt."""
        return self._with_graph(
            lambda graph: RelatedListings(find_related(graph, self._connection, listing_id, limit)),
            RelatedListings((), ("graph",)),
        )

    def picture(self, listing_id: int) -> GraphPicture:
        """Đồ thị quanh một tin, để vẽ."""
        return self._with_graph(
            lambda graph: draw(graph, self._connection, listing_id),
            GraphPicture((), (), ("graph",)),
        )

    def _with_graph[T](self, action: Callable[[GraphSearch], T], fallback: T) -> T:
        if self._graph is None:
            return fallback
        try:
            self._graph.check()
            return action(self._graph)
        except GraphError as error:
            logger.warning("Bỏ phần đồ thị: %s", error)
            return fallback

    def _ranked(self, level, words, vector, linked, conditions) -> list[tuple[FoundListing, float]]:
        branches = [
            retrieve.by_text(self._connection, words, level),
            retrieve.by_vector(self._connection, vector, level) if vector else [],
            retrieve.keep_matching(self._connection, ranking(linked or ()), level),
        ]
        if not any(branches):
            branches = [retrieve.by_date(self._connection, level)]
        fused = fuse(branches, self._weights.rrf)
        listings = read_listings(self._connection, list(fused))
        # Chấm theo điều kiện gốc, để tin được nới ít đứng trước tin được nới nhiều.
        return order(fused, listings, conditions, self._weights)

    def _linked(self, understanding: Understanding) -> tuple[Linked, ...] | None:
        if self._graph is None:
            return None
        try:
            return self._graph.conditions(understanding.mentions)
        except GraphError as error:
            logger.warning("Bỏ nhánh đồ thị: %s", error)
            return None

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
    def _notes(understanding: Understanding, has_links: bool) -> tuple[str, ...]:
        notes = [
            f"Tên khu vực có thể chỉ nhiều nơi, đã tìm tất cả: {', '.join(condition.names)}"
            for condition in understanding.conditions
            if isinstance(condition, InPlaces)
            and condition.strength is not Strength.EXCLUDED
            and _has_shared_name(condition.names)
        ]
        notes += [
            f"Không chắc bạn muốn hay không muốn “{words}”, nên chưa dùng để tìm. Nếu muốn, hãy"
            f" ghi “muốn {words}”; nếu không, hãy ghi “không {words}”"
            for words in understanding.unsure
        ]
        if not has_links:
            notes += [
                f"Chưa xét được quan hệ với {mention.entity.label}, chỉ dựa vào chữ trong tin"
                for mention in understanding.mentions
                if mention.relation is not Relation.IN
            ]
        return tuple(notes)


def _with_links(conditions: Sequence[Condition], linked: Sequence[Linked]) -> tuple[Condition, ...]:
    """Đồ thị trả lời thay các điều kiện "thuộc dự án, đường" đọc từ PostgreSQL."""
    return (*(c for c in conditions if not isinstance(c, BelongsTo)), *linked)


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


def open_service(
    connection: psycopg.Connection,
    embedder: Embedder,
    data_dir: Path,
    driver: neo4j.Driver | None = None,
    **options,
) -> SearchService:
    """`SearchService` với danh sách phường trong `data_dir`."""
    directory = PlaceDirectory.load(data_dir / "reference" / "hcmc_wards.json")
    graph = GraphSearch(driver, connection) if driver else None
    return SearchService(connection, embedder, directory, graph=graph, **options)
