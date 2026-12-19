"""Nhánh đồ thị trên dữ liệu mẫu. Cần PostgreSQL và Neo4j đang chạy."""

from dataclasses import replace

import neo4j
import pytest

from geoestate.search.conditions import Strength
from geoestate.search.entities import Entity, EntityKind, Mention, Relation
from geoestate.search.graph import (
    GraphError,
    GraphSearch,
    Link,
    Linked,
    near_together,
    ranking,
)
from geoestate.search.listing import read_listings
from geoestate.search.retrieve import by_date
from geoestate.search.service import Mode, SearchService

IN_PROJECT = {90000001, 90000002, 90000003, 90000022}


@pytest.fixture
def service(connection, graph_driver, graph_loaded, embedder, sample):
    graph = GraphSearch(graph_driver, connection)
    return SearchService(connection, embedder, sample.directory, graph=graph)


@pytest.fixture
def search(service):
    return lambda query: service.search(query, mode=Mode.HYBRID_GRAPH)


def linked(response):
    return [c for c in response.conditions if isinstance(c, Linked)]


def test_near_a_named_place_is_ordered_by_distance(search):
    response = search("nhà riêng gần ga Thủ Đức")
    [near] = linked(response)
    assert near.label == "Cách ga Thủ Đức không quá 1,5 km"
    assert response.results[0].listing.id == 90000016
    text = response.results[0].explanation.text
    assert "đường chim bay" in text
    assert "đường đi" in text


def test_distance_to_a_named_place_is_a_filter(search):
    response = search("cách ga Thủ Đức dưới 1 km")
    [near] = linked(response)
    assert near.strength is Strength.REQUIRED
    exact = [r.listing.id for r in response.results if r.tier == 0]
    assert exact
    assert all(near.links[i].km <= 1 for i in exact)


def _place(name, km_by_listing, near_km=1.5, asked_km=None):
    entity = Entity(EntityKind.AMENITY, name, (name,), "market")
    links = {i: Link("", km=km) for i, km in km_by_listing.items()}
    condition = Linked(
        strength=Strength.PREFERRED, entity=name, text=name, links=links, km=asked_km or near_km
    )
    return condition, Mention(entity, Relation.NEAR, Strength.PREFERRED, asked_km)


def _ranked(*places):
    conditions, mentions = zip(*places, strict=True)
    return ranking(near_together(conditions, mentions))


def test_two_places_rank_by_the_farther_one():
    # Tin 1 sát A mà xa B; tin 2 cách cả hai vừa phải. "Gần" của B rộng hơn của A.
    a = _place("A", {1: 0.1, 2: 1.2, 3: 9})
    b = _place("B", {1: 2.6, 2: 1.2, 3: 0.1}, near_km=3)
    assert _ranked(a, b) == [2, 1]


def test_two_places_far_apart_still_rank_listings_in_between():
    assert _ranked(_place("A", {1: 0.5, 2: 5}), _place("B", {1: 9.5, 2: 5})) == [2, 1]


def test_a_place_with_its_own_limit_is_scored_alone():
    a = _place("A", {1: 0.5}, asked_km=1)
    b = _place("B", {1: 1.0})
    conditions, mentions = zip(a, b, strict=True)
    assert near_together(conditions, mentions) == conditions


def test_not_near_a_named_place(search):
    response = search("căn hộ không gần ga Thủ Đức")
    [far] = linked(response)
    ids = [r.listing.id for r in response.results]
    assert ids
    assert all(far.links[i].km > 1.5 for i in ids)
    # 90000021 không có tọa độ nên không biết là gần hay xa.
    assert 90000021 not in ids


def test_project_members_come_first(search):
    response = search("căn hộ Vườn Xanh Mẫu")
    assert {r.listing.id for r in response.results[:4]} == IN_PROJECT
    assert "Thuộc dự án Vườn Xanh Mẫu" in response.results[0].explanation.text


def test_same_ward_as_a_project(search):
    response = search("căn hộ cùng phường với dự án Vườn Xanh Mẫu")
    exact = {r.listing.id for r in response.results if r.tier == 0}
    assert exact
    assert all(r.listing.ward == "Phường Tân Mỹ" for r in response.results if r.tier == 0)
    assert not exact <= IN_PROJECT


def test_near_a_project_uses_shared_amenities(search):
    response = search("shophouse gần dự án Vườn Xanh Mẫu")
    assert response.results[0].listing.id == 90000006
    assert "tiện ích lân cận" in response.results[0].explanation.text


@pytest.mark.parametrize("strength", list(Strength))
@pytest.mark.parametrize("km", [None, 1.0])
def test_sql_and_python_agree(search, connection, strength, km):
    [near] = linked(search("căn hộ gần ga Thủ Đức"))
    condition = replace(near, strength=strength, km=km)
    everything = by_date(connection, [])
    listings = read_listings(connection, everything)
    expected = {
        i
        for i in everything
        if strength is Strength.PREFERRED or condition.satisfied_by(listings[i])
    }
    assert set(by_date(connection, [condition])) == expected


def test_search_goes_on_without_the_graph(connection, graph_loaded, embedder, sample):
    with neo4j.GraphDatabase.driver(
        "bolt://127.0.0.1:1", connection_timeout=0.2, max_transaction_retry_time=0.1
    ) as driver:
        service = SearchService(
            connection, embedder, sample.directory, graph=GraphSearch(driver, connection)
        )
        response = service.search("căn hộ gần ga Thủ Đức", mode=Mode.HYBRID_GRAPH)
        assert response.degraded == ("graph",)
        assert response.results
        assert any("ga Thủ Đức" in note for note in response.notes)
        # Câu hỏi không cần đồ thị thì không bị ảnh hưởng.
        assert service.search("căn hộ Quận 7", mode=Mode.HYBRID_GRAPH).degraded == ()


def test_graph_of_other_data_is_refused(connection, graph_driver, graph_loaded):
    graph = GraphSearch(graph_driver, connection)
    graph._build = "dữ liệu khác"
    with pytest.raises(GraphError, match="data build"):
        graph.conditions([])
