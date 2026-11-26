"""API trên dữ liệu mẫu trong PostgreSQL và Neo4j."""

import json
import logging

import pytest
from fastapi.testclient import TestClient

from geoestate.api.app import create_app
from geoestate.api.backend import Backend
from geoestate.config import Settings
from geoestate.graph import open_graph
from geoestate.pipeline.load import load
from tests.conftest import FakeEmbedder
from tests.llm import FakeLlm, call, text

KEY = "sk-bi-mat-123"
HEADERS = {"X-LLM-Provider": "gemini", "X-LLM-Key": KEY}


class ReadyEmbedder(FakeEmbedder):
    def version(self):
        return "x"


@pytest.fixture(scope="module")
def settings(connection):
    return Settings().model_copy(update={"postgres_db": connection.info.dbname})


@pytest.fixture
def start(settings, graph_loaded):
    """Mở API, có thể đổi cấu hình và LLM giả."""
    clients = []

    def open_client(llm=None, **changes):
        changed = settings.model_copy(update=changes)
        app = create_app(Backend(changed, ReadyEmbedder(), open_graph(changed)), llm)
        clients.append(TestClient(app))
        return clients[-1].__enter__()

    yield open_client
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(start):
    return start()


def search(client, query="", **body):
    response = client.post("/search", json={"query": query, **body})
    assert response.status_code == 200, response.text
    return response.json()


def ids(body):
    return [r["listing"]["id"] for r in body["results"]]


def events(response):
    assert response.headers["content-type"].startswith("text/event-stream")
    blocks = [b.split("\n") for b in response.text.strip().split("\n\n")]
    return [(name[7:], json.loads(data[6:])) for name, data in blocks]


def test_status(client):
    assert client.get("/health").json() == {"status": "ok"}
    ready = client.get("/ready")
    assert (ready.status_code, ready.json()) == (200, {"ready": True, "degraded": []})


def test_search_explains_results(client):
    body = search(client, "căn hộ Quận 7 có hồ bơi gần công viên")
    assert body["data_date"] == "2026-10-04"
    first = body["results"][0]
    assert first["listing"]["property_type"] == {"code": "apartment", "label": "Căn hộ chung cư"}
    assert first["explanation"]
    assert first["met"]
    assert not any(c["is_filter"] for c in body["conditions"])


def test_filters_win_and_are_marked(client):
    body = search(client, "căn hộ", filters={"property_types": ["villa"], "price_max": 100})
    assert {r["listing"]["property_type"]["code"] for r in body["results"]} == {"villa"}
    assert {c["key"] for c in body["conditions"] if c["is_filter"]} == {
        "property_type",
        "price_billion",
    }


def test_filters_alone_are_enough(client):
    places = ["former_area:Quận 7"]
    body = search(client, filters={"places": places, "near": ["park"], "bedrooms_min": 1})
    assert ids(body)
    assert {r["listing"]["former_area"] for r in body["results"]} == {"Quận 7"}


def test_a_condition_can_be_removed_by_its_key(client):
    query = "căn hộ dưới 3 tỷ cùng phường với dự án Vườn Xanh Mẫu"
    keys = {c["key"] for c in search(client, query)["conditions"]}
    assert keys == {"property_type", "price_billion", "entity:Vườn Xanh Mẫu"}
    for key in keys:
        body = search(client, query, removed=[key])
        assert {c["key"] for c in body["conditions"]} == keys - {key}


def test_filter_options_can_be_sent_back(client):
    options = client.get("/filters").json()
    assert len(options["wards"]) == 168
    assert {p["id"] for p in options["llm_providers"]} >= {"gemini", "openai"}
    for ward in (options["wards"][0], options["former_areas"][0]):
        search(client, filters={"places": [ward["id"]]})
    for name in ("property_types", "legal_statuses", "furnishings", "house_directions"):
        search(client, filters={name: [o["code"] for o in options[name]]})
    for name in ("features", "near"):
        search(client, filters={name: [options[name][0]["code"]]})


@pytest.mark.parametrize(
    "body",
    [
        {"filters": {"property_types": ["lâu đài"]}},
        {"filters": {"near": ["biển"]}},
        {"filters": {"places": ["ward:0"]}},
        {"filters": {"price_min": 5, "price_max": 2}},
        {"filters": {"la": 1}},
        {"limit": 0},
        {"query": "a" * 501},
    ],
)
def test_bad_requests_are_explained(client, body):
    response = client.post("/search", json=body)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_listing_detail(client):
    body = client.get("/listings/90000001").json()
    assert body["listing"]["id"] == 90000001
    assert body["description"]
    assert body["data_date"] == "2026-10-04"
    for group in body["amenities"]:
        assert 1 <= len(group["items"]) <= 5


@pytest.mark.parametrize("path", ["", "/related", "/graph"])
@pytest.mark.parametrize("listing_id", [1, 90000009])  # 90000009 là tin đăng lại
def test_missing_listing(client, listing_id, path):
    response = client.get(f"/listings/{listing_id}{path}")
    assert (response.status_code, response.json()["code"]) == (404, "not_found")


def test_related_listings_have_reasons(client):
    body = client.get("/listings/90000001/related").json()
    found = {i["listing"]["id"]: i["reasons"] for i in body["items"]}
    assert 90000001 not in found
    assert "Cùng dự án Vườn Xanh Mẫu" in found[90000002]
    assert all(found.values())


def test_graph_is_connected_and_complete(client):
    body = client.get("/listings/90000001/graph").json()
    nodes = {n["id"]: n for n in body["nodes"]}
    assert len(nodes) == len(body["nodes"])
    assert {"listing", "ward", "former_area", "project", "amenity"} <= {
        n["kind"] for n in body["nodes"]
    }
    ends = {end for e in body["edges"] for end in (e["source"], e["target"])}
    assert ends == set(nodes)
    near = [e for e in body["edges"] if e["kind"] == "NEAR"]
    assert near
    assert all(e["km"] >= 0 and e["by_road"] is not None for e in near)
    categories = [n["category"] for n in body["nodes"] if n["kind"] == "amenity"]
    assert len(categories) == len(set(categories))


def test_listing_without_location_still_has_a_graph(client):
    assert client.get("/listings/90000021/related").status_code == 200
    body = client.get("/listings/90000021/graph").json()
    assert "listing:90000021" in {n["id"] for n in body["nodes"]}


def test_graph_down_is_stated(start):
    client = start(neo4j_port=1)
    assert client.get("/ready").json() == {"ready": True, "degraded": ["graph"]}
    for path in ("related", "graph"):
        body = client.get(f"/listings/90000001/{path}").json()
        assert body["degraded"] == ["graph"]


def test_database_down_is_a_clear_error(start):
    client = start(postgres_port=1)
    assert client.get("/ready").status_code == 503
    response = client.get("/listings/90000001")
    assert (response.status_code, response.json()["code"]) == (503, "search_unavailable")
    body = {"messages": [{"role": "user", "content": "chào"}]}
    [(name, data)] = events(client.post("/chat", json=body, headers=HEADERS))
    assert (name, data["code"]) == ("error", "search_unavailable")


def test_names_are_read_again_after_a_rebuild(start, connection):
    client = start()
    query = "căn hộ cùng phường với dự án Tên Mới Tinh"
    assert not any(c["key"].startswith("entity:") for c in search(client, query)["conditions"])
    connection.execute("UPDATE projects SET name = 'Tên Mới Tinh' WHERE name = 'Vườn Xanh Mẫu'")
    connection.execute("UPDATE build_info SET built_at = built_at + interval '1 second'")
    try:
        assert any(c["key"].startswith("entity:") for c in search(client, query)["conditions"])
    finally:
        connection.execute("UPDATE projects SET name = 'Vườn Xanh Mẫu' WHERE name = 'Tên Mới Tinh'")


def test_chat_streams_events(start):
    fake = FakeLlm(
        call("search_listings", {"query": "căn hộ Quận 7 có hồ bơi"}),
        text("Xem ", "[tin:90000001] nhé"),
    )
    body = {"messages": [{"role": "user", "content": "Tìm căn hộ Quận 7"}]}
    found = events(start(fake).post("/chat", json=body, headers=HEADERS))
    names = [name for name, _ in found]
    assert names[:2] == ["status", "search"]
    assert set(names[2:-1]) == {"text"}
    assert found[-1] == ("done", {"cited": [90000001]})
    assert found[1][1]["results"][0]["listing"]["id"]


def test_chat_needs_a_key_and_never_shows_it(start, caplog):
    caplog.set_level(logging.DEBUG)
    body = {"messages": [{"role": "user", "content": "chào"}]}
    client = start(FakeLlm((401, f"bad {KEY}"), (401, f"bad {KEY}")))
    assert client.post("/chat", json=body).json()["code"] == "llm_key_required"
    chat = client.post("/chat", json=body, headers=HEADERS)
    check = client.post("/llm/check", headers=HEADERS)
    assert events(chat)[-1][1]["code"] == "llm_key_invalid"
    assert (check.status_code, check.json()["code"]) == (400, "llm_key_invalid")
    assert KEY not in chat.text + check.text + caplog.text


def test_check_accepts_a_working_key(start):
    fake = FakeLlm(text("OK"))
    response = start(fake).post("/llm/check", headers={**HEADERS, "X-LLM-Model": "m1"})
    assert response.json() == {"provider": "gemini", "model": "m1"}
    assert fake.bodies[0]["tools"]


@pytest.mark.parametrize(
    "messages", [[], [{"role": "assistant", "content": "a"}], [{"role": "system", "content": "a"}]]
)
def test_chat_must_end_with_a_question(client, messages):
    response = client.post("/chat", json={"messages": messages}, headers=HEADERS)
    assert response.status_code == 422


def test_empty_database_is_a_clear_error(start, connection, dataset):
    connection.execute("DROP TABLE build_info")
    try:
        assert start().get("/filters").json()["code"] == "search_unavailable"
    finally:
        load(connection, dataset)
