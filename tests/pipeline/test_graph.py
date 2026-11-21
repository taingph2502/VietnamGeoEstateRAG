"""Cần PostgreSQL và Neo4j đang chạy, xem `tests/conftest.py`."""

import pytest

from geoestate.pipeline import graph
from geoestate.pipeline.models import PipelineError


def scalar(driver, query, build="test"):
    return driver.execute_query(query, build=build).records[0][0]


def test_loading_twice_gives_the_same_graph(connection, graph_driver, graph_loaded):
    assert graph.load_graph(connection, graph_driver) == graph_loaded
    nodes = scalar(graph_driver, "MATCH (n {build: $build}) RETURN count(n)")
    assert nodes == sum(graph_loaded[label] for label in graph._LABELS) + 1
    assert graph_loaded["Listing"] == 23


def test_nodes_hold_only_identifiers(graph_driver, graph_loaded):
    for label in graph._LABELS:
        keys = graph_driver.execute_query(
            f"MATCH (n:{label} {{build: 'test'}}) UNWIND keys(n) AS key "
            "RETURN collect(DISTINCT key) AS keys"
        ).records[0]["keys"]
        assert set(keys) <= {"id", "build", "name", "normalized_name", "category"}


def test_builds_do_not_mix(graph_driver, graph_loaded):
    query = "MATCH (a {build: $build})--(b) WHERE b.build <> $build RETURN count(*)"
    assert scalar(graph_driver, query) == 0


def test_incomplete_graph_has_no_build_node(connection, graph_driver, graph_loaded, monkeypatch):
    key = ("Listing", "IN_WARD", "Ward")
    # Mã phường không tồn tại nên không tạo được quan hệ nào.
    broken = "SELECT id AS source, 'x' AS target FROM listings WHERE duplicate_of IS NULL"
    with monkeypatch.context() as patch:
        patch.setitem(graph._EDGES, key, broken)
        with pytest.raises(PipelineError, match="IN_WARD"):
            graph.load_graph(connection, graph_driver)
    assert scalar(graph_driver, "MATCH (b:Build {build: $build}) RETURN count(b)") == 0
    graph.load_graph(connection, graph_driver)
