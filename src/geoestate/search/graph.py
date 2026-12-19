"""Nhánh đồ thị: bắt đầu từ thực thể trong câu hỏi, đi theo quan hệ tới tin.

Mỗi thực thể cho một điều kiện mang sẵn bằng chứng của từng tin. Nhánh này không cắt số lượng;
bộ lọc chung được áp trên toàn bộ tin nó tìm thấy.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

import neo4j
import psycopg
from neo4j.exceptions import DriverError, Neo4jError

from geoestate.domain.boundaries import distance_km
from geoestate.domain.catalog import AMENITY_CATEGORIES
from geoestate.search.conditions import Condition, Strength, number
from geoestate.search.entities import EntityKind, Mention, Relation
from geoestate.search.listing import FoundListing

logger = logging.getLogger(__name__)


class GraphError(Exception):
    """Neo4j không phản hồi, hoặc chưa nạp bản dữ liệu đang dùng."""


@dataclass(frozen=True)
class Link:
    """Đường đi từ thực thể tới một tin."""

    evidence: str
    score: float = 1.0
    km: float | None = None


@dataclass(frozen=True, kw_only=True)
class Linked(Condition):
    """Tin nối với một thực thể có tên.

    `km` là giới hạn khoảng cách chim bay khi thực thể là một địa điểm. Mọi tin được so bằng cùng
    một thước đo, vì chỉ các tin có liên kết sẵn mới có quãng đường đi. Tin không rõ khoảng cách
    không đạt cả "gần" lẫn "không gần". `together` thay điểm riêng khi câu hỏi nêu nhiều nơi.
    """

    entity: str
    text: str
    links: dict[int, Link] = field(hash=False, repr=False)
    km: float | None = None
    together: dict[int, float] | None = field(default=None, hash=False, repr=False)

    @property
    def subject(self):
        return f"entity:{self.entity}"

    @property
    def _is_far(self) -> bool:
        return self.strength is Strength.EXCLUDED and self.km is not None

    def sql(self):
        if self._is_far:
            return "l.id <> ALL(%s)", [[i for i, x in self.links.items() if x.km > self.km]]
        ids = [i for i, x in self.links.items() if self.km is None or x.km <= self.km]
        return "l.id = ANY(%s)", [ids]

    def matches(self, listing):
        link = self.links.get(listing.id)
        if link is None:
            return self._is_far
        return self.km is None or link.km <= self.km

    def link_score(self, listing_id: int) -> float:
        if self.together is not None:
            return self.together.get(listing_id, 0.0)
        link = self.links.get(listing_id)
        if link is None:
            return 0.0
        return link.score if self.km is None else max(0.0, 1 - link.km / (2 * self.km))

    def score(self, listing):
        return None if self.strength is Strength.EXCLUDED else self.link_score(listing.id)

    @property
    def _words(self):
        return self.text if self.km is None else f"{self.text} không quá {number(self.km)} km"

    @property
    def label(self):
        if self._is_far:
            return f"{self.text} trên {number(self.km)} km"
        return super().label

    def evidence(self, listing: FoundListing) -> str:
        link = self.links.get(listing.id)
        return link.evidence if link else f"Không thấy liên hệ với {self.entity}"

    def widened(self, ratio: float) -> "Linked":
        return self if self.km is None else replace(self, km=self.km * (1 + ratio))


_MEMBER_EDGE = {
    EntityKind.PROJECT: ("PART_OF", "Project"),
    EntityKind.STREET: ("ON_STREET", "Street"),
}

_AMENITY_LINKS = """
    MATCH (a:Amenity {build: $build})<-[n:NEAR]-(l:Listing)
    WHERE a.id IN $ids
    RETURN l.id AS listing, a.id AS amenity, n.driving_km AS driving_km
"""
_MEMBERS = """
    MATCH (e:%(label)s {build: $build})<-[:%(edge)s]-(l:Listing)
    WHERE e.id IN $ids
    RETURN l.id AS listing
"""
_SAME_WARD = """
    MATCH (e:%(label)s {build: $build})<-[:%(edge)s]-(:Listing)-[:IN_WARD]->(w:Ward)
    WHERE e.id IN $ids
    WITH DISTINCT w
    MATCH (w)<-[:IN_WARD]-(l:Listing)
    RETURN l.id AS listing, w.name AS ward
"""
# Hai tin càng có chung nhiều tiện ích gần nhất thì càng gần nhau.
_SHARED_AMENITIES = """
    MATCH (e:%(label)s {build: $build})<-[:%(edge)s]-(:Listing)-[:NEAR]->(a:Amenity)
    WHERE e.id IN $ids
    WITH DISTINCT a
    MATCH (a)<-[:NEAR]-(l:Listing)
    WITH l, count(a) AS shared
    RETURN l.id AS listing, shared, COUNT { (l)-[:NEAR]->() } AS total
"""


class GraphSearch:
    def __init__(self, driver: neo4j.Driver, connection: psycopg.Connection):
        self._driver = driver
        self._connection = connection
        self._build = connection.execute("SELECT input_hash FROM build_info").fetchone()[0]

    def conditions(self, mentions: Sequence[Mention]) -> tuple[Linked, ...]:
        """Điều kiện của từng thực thể, cùng thứ tự.

        Raises:
            GraphError: Không đọc được đồ thị.
        """
        self.check()
        return near_together([self._condition(mention) for mention in mentions], mentions)

    def check(self) -> None:
        """Báo lỗi nếu Neo4j đang tắt hoặc giữ bản dữ liệu khác PostgreSQL."""
        try:
            # `execute_query` luôn thử lại ít nhất một lần; `session.run` thì không, nên khi Neo4j
            # tắt người dùng chỉ chờ một lần kết nối.
            with self._driver.session(default_access_mode=neo4j.READ_ACCESS) as session:
                build = session.run("MATCH (b:Build {build: $build}) RETURN b", build=self._build)
                is_loaded = build.single() is not None
        except (DriverError, Neo4jError) as error:
            raise GraphError(f"Không đọc được Neo4j: {error}") from error
        if not is_loaded:
            raise GraphError("Neo4j chưa có bản dữ liệu đang dùng, cần chạy `geoestate data build`")

    def read(self, query: str, **parameters) -> list[neo4j.Record]:
        """Chạy truy vấn chỉ đọc; `$build` là bản dữ liệu đang dùng."""
        try:
            return self._driver.execute_query(
                query, build=self._build, routing_=neo4j.RoutingControl.READ, **parameters
            ).records
        except (DriverError, Neo4jError) as error:
            raise GraphError(f"Không đọc được Neo4j: {error}") from error

    def _condition(self, mention: Mention) -> Linked:
        entity = mention.entity
        options = {"strength": mention.strength, "locked": mention.locked, "entity": entity.label}
        if entity.kind is EntityKind.AMENITY:
            return Linked(
                text=f"Cách {entity.label}",
                links=self._distances(mention),
                km=mention.km or AMENITY_CATEGORIES[entity.category].near_km,
                **options,
            )

        edge, label = _MEMBER_EDGE[entity.kind]
        names = {"edge": edge, "label": label}
        is_project = entity.kind is EntityKind.PROJECT
        what = "dự án" if is_project else "đường"
        belongs = f"Thuộc dự án {entity.label}" if is_project else f"Trên đường {entity.label}"
        members = {
            row["listing"]: Link(belongs)
            for row in self.read(_MEMBERS % names, ids=list(entity.ids))
        }
        match mention.relation:
            case Relation.IN:
                return Linked(text=belongs, links=members, **options)
            case Relation.SAME_WARD:
                links = {
                    row["listing"]: Link(f"Cùng {row['ward']} với {what} {entity.label}")
                    for row in self.read(_SAME_WARD % names, ids=list(entity.ids))
                }
                return Linked(text=f"Cùng phường với {what} {entity.label}", links=links, **options)
        links = {}
        for row in self.read(_SHARED_AMENITIES % names, ids=list(entity.ids)):
            shared, total = row["shared"], row["total"]
            text = f"Chung {shared}/{total} tiện ích lân cận với {what} {entity.label}"
            links[row["listing"]] = Link(text, shared / total)
        return Linked(text=f"Gần {what} {entity.label}", links=links | members, **options)

    def _distances(self, mention: Mention) -> dict[int, Link]:
        """Khoảng cách từ mọi tin có tọa độ tới địa điểm.

        Đồ thị chỉ giữ 5 tiện ích gần nhất mỗi nhóm của từng tin, nên tin không có liên kết sẵn
        được tính theo đường chim bay.
        """
        ids = list(mention.entity.ids)
        points = self._connection.execute(
            "SELECT id, latitude, longitude FROM amenities WHERE id = ANY(%s)", (ids,)
        ).fetchall()
        driving = {
            (row["listing"], row["amenity"]): row["driving_km"]
            for row in self.read(_AMENITY_LINKS, ids=ids)
        }
        links = {}
        for listing_id, latitude, longitude in self._connection.execute(
            "SELECT id, latitude, longitude FROM listings"
            " WHERE latitude IS NOT NULL AND duplicate_of IS NULL"
        ):
            km, amenity = min(
                (distance_km((latitude, longitude), (lat, lon)), amenity_id)
                for amenity_id, lat, lon in points
            )
            by_road = driving.get((listing_id, amenity))
            path = f", {number(by_road)} km đường đi" if by_road is not None else ""
            evidence = f"Cách {mention.entity.label} {number(km)} km đường chim bay{path}"
            links[listing_id] = Link(evidence, km=km)
        return links


def near_together(conditions: Sequence[Linked], mentions: Sequence[Mention]) -> tuple[Linked, ...]:
    """Chấm chung các nơi cần gần cùng lúc, theo nơi xa tin nhất.

    Nếu lấy trung bình điểm từng nơi, tin sát một nơi mà xa nơi kia sẽ thắng tin gần vừa phải cả
    hai. Nơi có giới hạn km do người dùng nêu đã được lọc nên vẫn chấm riêng.
    """
    is_shared = [
        c.km is not None and m.km is None and c.strength is not Strength.EXCLUDED
        for c, m in zip(conditions, mentions, strict=True)
    ]
    places = [c for c, shared in zip(conditions, is_shared, strict=True) if shared]
    if len(places) < 2:
        return tuple(conditions)
    ids = set.intersection(*(set(c.links) for c in places))
    farthest = {i: max(c.links[i].km for c in places) for i in ids}
    # Hai nơi cách nhau quá xa thì không tin nào gần cả hai; khi đó lấy tin tốt nhất làm mốc.
    scale = max(min(c.km for c in places), min(farthest.values(), default=0.0))
    scores = {i: max(0.0, 1 - km / (2 * scale)) for i, km in farthest.items()}
    return tuple(
        replace(c, together=scores) if shared else c
        for c, shared in zip(conditions, is_shared, strict=True)
    )


def ranking(conditions: Sequence[Linked]) -> list[int]:
    """Tin có liên hệ với mọi thực thể được hỏi, liên hệ yếu nhất càng mạnh thì càng đứng trước."""
    wanted = [c for c in conditions if c.strength is not Strength.EXCLUDED]
    if not wanted:
        return []
    ids = set.intersection(*(set(c.links) for c in wanted))
    scores = {i: min(c.link_score(i) for c in wanted) for i in ids}
    return sorted((i for i in ids if scores[i] > 0), key=lambda i: (-scores[i], i))
