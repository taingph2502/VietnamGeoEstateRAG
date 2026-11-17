"""Cần PostgreSQL đang chạy, xem fixture `connection`."""

from dataclasses import replace

import psycopg
import pytest

from geoestate.pipeline.load import load
from geoestate.pipeline.models import PipelineError

TABLES = {
    "wards": "id",
    "former_areas": "id",
    "ward_former_areas": "ward_id, former_area_id",
    "streets": "id",
    "projects": "id",
    "listings": "id",
    "amenities": "id",
    "listing_amenities": "listing_id, amenity_id",
}


def content(connection):
    return {
        table: connection.execute(f"SELECT * FROM {table} ORDER BY {key}").fetchall()
        for table, key in TABLES.items()
    }


def test_loading_twice_gives_the_same_content(connection, dataset):
    counts = load(connection, dataset)
    first = content(connection)
    load(connection, dataset)
    assert content(connection) == first
    assert {table: len(rows) for table, rows in first.items()} == counts
    assert counts["wards"] == 168
    assert connection.execute("SELECT count(*) FROM build_info").fetchone() == (1,)


def test_listing_columns(connection, dataset):
    load(connection, dataset)
    row = connection.execute(
        """
        SELECT w.name, f.name, s.name, p.name, l.price_billion, l.features,
               l.search_vector @@ to_tsquery('simple', 'vuon & xanh & quan'),
               vector_dims(l.embedding)
        FROM listings l
        JOIN wards w ON w.id = l.ward_id
        JOIN former_areas f ON f.id = l.former_area_id
        JOIN streets s ON s.id = l.street_id
        JOIN projects p ON p.id = l.project_id
        WHERE l.id = 90000001
        """
    ).fetchone()
    assert row[:4] == ("Phường Tân Mỹ", "Quận 7", "Tôn Dật Tiên", "Vườn Xanh Mẫu")
    assert float(row[4]) == 5.2
    assert "pool" in row[5]
    assert row[6:] == (True, 1024)


def test_failed_load_keeps_the_old_data(connection, dataset):
    load(connection, dataset)
    before = content(connection)
    twice = replace(dataset, links=[*dataset.links, dataset.links[0]])
    with pytest.raises((psycopg.errors.UniqueViolation, PipelineError)):
        load(connection, twice)
    assert content(connection) == before


def test_searchable_listing_must_have_a_vector(connection, dataset):
    with pytest.raises(psycopg.errors.CheckViolation):
        load(connection, replace(dataset, vectors={}))
