import hashlib
import os
from dataclasses import replace
from datetime import date
from pathlib import Path

import psycopg
import pytest
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import ValidationError

from geoestate.config import Settings
from geoestate.embedding import DIMENSIONS
from geoestate.graph import open_graph
from geoestate.pipeline.build import transform
from geoestate.pipeline.embed import embed_texts, search_text
from geoestate.pipeline.graph import load_graph, remove_builds
from geoestate.pipeline.load import Dataset, load

DATABASE = "geoestate_test"
GRAPH_BUILD = "test"
DATA = Path(__file__).parents[1] / "data"


@pytest.fixture(scope="session")
def reference() -> Path:
    return DATA / "reference"


@pytest.fixture(scope="session")
def sample_dir() -> Path:
    return DATA / "sample"


@pytest.fixture(scope="session")
def sample(sample_dir, reference):
    """Dữ liệu mẫu sau ba bước đầu của pipeline. Không sửa trong test."""
    return transform(sample_dir, reference)


class FakeEmbedder:
    """Vector tất định theo nội dung, thay cho Ollama."""

    model = "fake"

    def __init__(self):
        self.calls = 0

    def embed(self, texts):
        self.calls += len(texts)
        return [self._vector(text) for text in texts]

    @staticmethod
    def _vector(text):
        digest = hashlib.sha256(text.encode()).digest()
        return [byte / 255 for byte in digest] * (DIMENSIONS // len(digest))


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture(scope="module")
def connection():
    """Database riêng `geoestate_test`, tạo lại cho mỗi module test. Cần PostgreSQL đang chạy."""
    try:
        settings = Settings()
        admin = psycopg.connect(settings.postgres_dsn, autocommit=True)
    except (ValidationError, psycopg.OperationalError):
        if os.environ.get("CI"):
            raise
        pytest.skip("PostgreSQL không chạy")
    with admin:
        admin.execute(f"DROP DATABASE IF EXISTS {DATABASE} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {DATABASE}")
    test_settings = settings.model_copy(update={"postgres_db": DATABASE})
    with psycopg.connect(test_settings.postgres_dsn, autocommit=True) as connection:
        yield connection


@pytest.fixture(scope="session")
def dataset(sample, tmp_path_factory):
    """Dữ liệu mẫu, đủ để ghi vào PostgreSQL. Không sửa trong test."""
    embedder = FakeEmbedder()
    texts = {i.id: search_text(i) for i in sample.listings if i.duplicate_of is None}
    return Dataset(
        data_date=date(2026, 10, 4),
        input_hash=sample.input_hash,
        embedding_model=embedder.model,
        places=sample.directory.places,
        listings=sample.listings,
        amenities=list(sample.amenities.values()),
        links=sample.links,
        vectors=embed_texts(texts, embedder, tmp_path_factory.mktemp("cache") / "cache.sqlite"),
    )


@pytest.fixture(scope="module")
def graph_driver():
    """Neo4j đang chạy. Test nạp đồ thị với `build` riêng nên không đụng dữ liệu thật."""
    try:
        driver = open_graph(Settings())
        driver.verify_connectivity()
    except (ValidationError, DriverError, Neo4jError):
        if os.environ.get("CI"):
            raise
        pytest.skip("Neo4j không chạy")
    with driver:
        yield driver
        remove_builds(driver, "=", GRAPH_BUILD)


@pytest.fixture(scope="module")
def graph_loaded(connection, dataset, graph_driver):
    """Dữ liệu mẫu trong cả PostgreSQL và Neo4j; trả về số lượng đã nạp vào Neo4j."""
    load(connection, replace(dataset, input_hash=GRAPH_BUILD))
    return load_graph(connection, graph_driver)
