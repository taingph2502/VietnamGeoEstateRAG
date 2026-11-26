"""Tin liên quan và hình đồ thị quanh một tin. Quan hệ đọc từ Neo4j, nội dung từ PostgreSQL."""

from collections import defaultdict
from dataclasses import dataclass, field

import psycopg

from geoestate.domain.catalog import AMENITY_CATEGORIES, PROPERTY_TYPES
from geoestate.search.conditions import number
from geoestate.search.graph import GraphSearch
from geoestate.search.listing import FoundListing, read_listings

# Quan hệ càng hẹp càng nặng: cùng dự án nói nhiều hơn cùng phường. Tổng bằng 1.
_WEIGHTS = {"project": 0.4, "street": 0.2, "ward": 0.1, "amenities": 0.3}
_CANDIDATES = 100
_CLOSE = 0.15  # Giá hoặc diện tích lệch không quá 15% thì nêu thành lý do
_DRAWN_LISTINGS = 5


@dataclass(frozen=True)
class RelatedListing:
    listing: FoundListing
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class RelatedListings:
    items: tuple[RelatedListing, ...]
    degraded: tuple[str, ...] = ()


@dataclass(frozen=True)
class GraphNode:
    """`id` là duy nhất trong hình; `listing_id` chỉ có với tin, `category` chỉ có với tiện ích."""

    id: str
    kind: str
    label: str
    listing_id: int | None = None
    category: str | None = None


@dataclass(frozen=True)
class GraphEdge:
    """`km` và `by_road` chỉ có với quan hệ NEAR."""

    source: str
    target: str
    kind: str
    km: float | None = None
    by_road: bool | None = None


@dataclass(frozen=True)
class GraphPicture:
    nodes: tuple[GraphNode, ...]
    edges: tuple[GraphEdge, ...]
    degraded: tuple[str, ...] = ()


_SHARED = """
    MATCH (s:Listing {build: $build, id: $id})
    CALL (s) {
        MATCH (s)-[:PART_OF]->(e)<-[:PART_OF]-(l:Listing)
        RETURN l.id AS listing, 'project' AS kind, e.name AS name, 1 AS shared
        UNION ALL
        MATCH (s)-[:ON_STREET]->(e)<-[:ON_STREET]-(l:Listing)
        RETURN l.id AS listing, 'street' AS kind, e.name AS name, 1 AS shared
        UNION ALL
        MATCH (s)-[:IN_WARD]->(e)<-[:IN_WARD]-(l:Listing)
        RETURN l.id AS listing, 'ward' AS kind, e.name AS name, 1 AS shared
        UNION ALL
        MATCH (s)-[:NEAR]->(a)<-[:NEAR]-(l:Listing)
        RETURN l.id AS listing, 'amenities' AS kind, null AS name, count(a) AS shared
    }
    RETURN listing, kind, name, shared, COUNT { (s)-[:NEAR]->() } AS total
"""


@dataclass
class _Ties:
    """Các quan hệ chung của một tin với tin đang xem."""

    strength: float = 0.0
    reasons: dict[str, str] = field(default_factory=dict)


def _ties(graph: GraphSearch, listing_id: int) -> dict[int, _Ties]:
    ties: dict[int, _Ties] = defaultdict(_Ties)
    for row in graph.read(_SHARED, id=listing_id):
        kind, name = row["kind"], row["name"]
        tie = ties[row["listing"]]
        share = row["shared"] / row["total"] if kind == "amenities" else 1
        tie.strength += _WEIGHTS[kind] * share
        tie.reasons[kind] = {
            "project": f"Cùng dự án {name}",
            "street": f"Cùng đường {name}",
            "ward": f"Cùng {name}",
            "amenities": f"Chung {row['shared']}/{row['total']} tiện ích lân cận",
        }[kind]
    return ties


def _closeness(ours: float | None, theirs: float | None) -> float:
    """1 khi bằng nhau, 0 khi gấp đôi trở lên hoặc không rõ."""
    if not ours or not theirs:
        return 0.0
    return max(0.0, 2 - max(ours, theirs) / min(ours, theirs))


def _likeness(source: FoundListing, other: FoundListing) -> tuple[float, list[str]]:
    """Mức giống nhau về loại nhà, giá, diện tích và những điểm đáng nêu."""
    price = _closeness(source.price_billion, other.price_billion)
    area = _closeness(source.area_m2, other.area_m2)
    is_same_type = source.property_type == other.property_type
    reasons = []
    if is_same_type:
        reasons.append(f"Cùng loại {PROPERTY_TYPES[other.property_type].label.lower()}")
    if price >= 1 - _CLOSE:
        reasons.append(f"Giá gần bằng: {number(other.price_billion)} tỷ")
    if area >= 1 - _CLOSE:
        reasons.append(f"Diện tích gần bằng: {number(other.area_m2)} m²")
    return (is_same_type + price + area) / 3, reasons


def find_related(
    graph: GraphSearch, connection: psycopg.Connection, listing_id: int, limit: int
) -> tuple[RelatedListing, ...]:
    """Tin có quan hệ chung, xếp theo mức gắn kết cộng mức giống nhau.

    Raises:
        GraphError: Không đọc được đồ thị.
    """
    ties = _ties(graph, listing_id)
    nearest = sorted(ties, key=lambda i: (-ties[i].strength, i))[:_CANDIDATES]
    listings = read_listings(connection, [listing_id, *nearest])
    source = listings.pop(listing_id, None)
    if source is None:
        return ()
    scored = []
    for i, listing in listings.items():
        likeness, reasons = _likeness(source, listing)
        shared = [ties[i].reasons[kind] for kind in _WEIGHTS if kind in ties[i].reasons]
        scored.append((ties[i].strength + likeness, RelatedListing(listing, (*shared, *reasons))))
    scored.sort(key=lambda item: (-item[0], item[1].listing.id))
    return tuple(item for _, item in scored[:limit])


# Mỗi nhóm tiện ích chỉ vẽ một địa điểm gần nhất để hình còn đọc được.
_AROUND = """
    MATCH (s:Listing {build: $build, id: $id})
    CALL (s) {
        MATCH (s)-[:IN_WARD|IN_FORMER_AREA|ON_STREET|PART_OF]->(n)
        RETURN n
        UNION
        MATCH (s)-[r:NEAR]->(a:Amenity)
        WITH a, r ORDER BY coalesce(r.driving_km, r.straight_km), a.id
        WITH a.category AS category, collect(a)[0] AS n
        RETURN n
    }
    RETURN labels(n)[0] AS label, n.id AS id, n.name AS name, n.category AS category
"""
# Chỉ ba nhãn này có quan hệ đi ra.
_SOURCES = ("Listing", "Ward", "Street")
_BETWEEN = """
    UNWIND $sources AS source
    MATCH (x:%s {build: $build, id: source})-[r]->(y)
    WHERE any(b IN $nodes WHERE b.id = y.id AND b.label = labels(y)[0])
    RETURN x.id AS source, labels(y)[0] AS target_label, y.id AS target, type(r) AS kind,
           r.driving_km AS driving_km, r.straight_km AS straight_km
"""
_KINDS = {
    "Listing": "listing",
    "Ward": "ward",
    "FormerArea": "former_area",
    "Street": "street",
    "Project": "project",
    "Amenity": "amenity",
}


def draw(graph: GraphSearch, connection: psycopg.Connection, listing_id: int) -> GraphPicture:
    """Tin, các nút quanh nó, vài tin liên quan và mọi quan hệ giữa chúng.

    Raises:
        GraphError: Không đọc được đồ thị.
    """
    source = read_listings(connection, [listing_id])[listing_id]
    listings = [
        source,
        *(r.listing for r in find_related(graph, connection, listing_id, _DRAWN_LISTINGS)),
    ]
    nodes = {
        ("Listing", x.id): GraphNode(f"listing:{x.id}", "listing", x.title, x.id) for x in listings
    }
    for row in graph.read(_AROUND, id=listing_id):
        kind, category = _KINDS[row["label"]], row["category"]
        name = row["name"] or f"{AMENITY_CATEGORIES[category].label} chưa có tên"
        nodes[row["label"], row["id"]] = GraphNode(
            f"{kind}:{row['id']}", kind, name, category=category
        )
    drawn = [{"label": label, "id": node_id} for label, node_id in nodes]
    edges = []
    for label in _SOURCES:
        sources = [node_id for owner, node_id in nodes if owner == label]
        for row in graph.read(_BETWEEN % label, sources=sources, nodes=drawn):
            by_road = row["driving_km"] is not None
            edges.append(
                GraphEdge(
                    nodes[label, row["source"]].id,
                    nodes[row["target_label"], row["target"]].id,
                    row["kind"],
                    row["driving_km"] if by_road else row["straight_km"],
                    by_road if row["kind"] == "NEAR" else None,
                )
            )
    linked = {end for edge in edges for end in (edge.source, edge.target)} | {
        f"listing:{source.id}"
    }
    return GraphPicture(
        tuple(node for node in nodes.values() if node.id in linked),
        tuple(sorted(edges, key=lambda e: (e.source, e.target, e.kind))),
    )
