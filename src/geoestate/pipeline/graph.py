"""Nạp Neo4j từ PostgreSQL.

Mọi node mang `build` là mã băm dữ liệu vào, nên bản mới được nạp cạnh bản cũ mà không lẫn nhau.
Node `Build` được ghi cuối cùng: thấy nó nghĩa là đồ thị đã đủ.
"""

from collections.abc import Iterator

import neo4j
import psycopg
from psycopg.rows import dict_row

from geoestate.pipeline.models import PipelineError

_LABELS = ("Listing", "Ward", "FormerArea", "Street", "Project", "Amenity")
_BATCH = 5000

# Tin đăng lại không được tìm kiếm nên không vào đồ thị.
_NODES = {
    "Ward": "SELECT id, name, normalized_name FROM wards",
    "FormerArea": "SELECT id, name, normalized_name FROM former_areas",
    "Street": "SELECT id, name, normalized_name FROM streets",
    "Project": "SELECT id, name, normalized_name FROM projects",
    "Amenity": "SELECT id, name, normalized_name, category FROM amenities",
    "Listing": "SELECT id FROM listings WHERE duplicate_of IS NULL",
}
_LISTING_EDGE = (
    "SELECT id AS source, {} AS target FROM listings WHERE duplicate_of IS NULL AND {} IS NOT NULL"
)
_EDGES = {
    ("Listing", "IN_WARD", "Ward"): _LISTING_EDGE.format("ward_id", "ward_id"),
    ("Listing", "IN_FORMER_AREA", "FormerArea"): _LISTING_EDGE.format(
        "former_area_id", "former_area_id"
    ),
    ("Listing", "ON_STREET", "Street"): _LISTING_EDGE.format("street_id", "street_id"),
    ("Listing", "PART_OF", "Project"): _LISTING_EDGE.format("project_id", "project_id"),
    ("Ward", "MAPPED_FROM", "FormerArea"): (
        "SELECT ward_id AS source, former_area_id AS target FROM ward_former_areas"
    ),
    ("Street", "IN_WARD", "Ward"): "SELECT id AS source, ward_id AS target FROM streets",
    ("Listing", "NEAR", "Amenity"): """
        SELECT k.listing_id AS source, k.amenity_id AS target, k.rank, k.straight_km,
               k.driving_km, k.driving_minutes
        FROM listing_amenities k JOIN listings l ON l.id = k.listing_id
        WHERE l.duplicate_of IS NULL
    """,
}


def _batches(connection: psycopg.Connection, query: str) -> Iterator[list[dict]]:
    with connection.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query)
        while rows := cursor.fetchmany(_BATCH):
            yield rows


def remove_builds(driver: neo4j.Driver, where: str, build: str) -> None:
    """Xóa các bản có `build` thỏa `where`, node `Build` trước để không ai đọc bản dở dang."""
    for label in ("Build", *_LABELS):
        with driver.session() as session:
            session.run(
                f"MATCH (n:{label}) WHERE n.build {where} $build "
                f"CALL (n) {{ DETACH DELETE n }} IN TRANSACTIONS OF 1000 ROWS",
                build=build,
            ).consume()


def load_graph(connection: psycopg.Connection, driver: neo4j.Driver) -> dict[str, int]:
    """Nạp bản đồ thị ứng với dữ liệu đang có trong PostgreSQL; trả về số node và quan hệ.

    Raises:
        PipelineError: Số lượng trong Neo4j không khớp PostgreSQL.
    """
    build = connection.execute("SELECT input_hash FROM build_info").fetchone()[0]
    for label in _LABELS:
        driver.execute_query(
            f"CREATE CONSTRAINT {label.lower()}_key IF NOT EXISTS "
            f"FOR (n:{label}) REQUIRE (n.build, n.id) IS UNIQUE"
        )
    remove_builds(driver, "=", build)

    counts: dict[str, int] = {}
    for label, query in _NODES.items():
        counts[label] = 0
        for rows in _batches(connection, query):
            _, summary, _ = driver.execute_query(
                f"UNWIND $rows AS row CREATE (n:{label} {{build: $build}}) SET n += row",
                rows=rows,
                build=build,
            )
            counts[label] += summary.counters.nodes_created
    for (source, kind, target), query in _EDGES.items():
        created = 0
        for rows in _batches(connection, query):
            _, summary, _ = driver.execute_query(
                f"""
                UNWIND $rows AS row
                MATCH (a:{source} {{build: $build, id: row.source}})
                MATCH (b:{target} {{build: $build, id: row.target}})
                CREATE (a)-[r:{kind}]->(b)
                SET r += row, r.source = null, r.target = null
                """,
                rows=rows,
                build=build,
            )
            created += summary.counters.relationships_created
        counts[f"{source}-{kind}-{target}"] = created

    queries = [*_NODES.values(), *_EDGES.values()]
    for (name, count), query in zip(counts.items(), queries, strict=True):
        expected = connection.execute(f"SELECT count(*) FROM ({query}) AS source").fetchone()[0]
        if count != expected:
            raise PipelineError(f"Neo4j có {count} {name}, PostgreSQL có {expected}")
    driver.execute_query("CREATE (:Build {build: $build})", build=build)
    return counts
