import json
from dataclasses import replace

import httpx
import pytest

from geoestate.config import Settings
from geoestate.embedding import Embedder, EmbeddingError
from geoestate.pipeline.embed import MAX_DESCRIPTION, embed_texts, heading, search_text


def test_search_text_has_type_project_and_old_district(sample):
    text = search_text(sample.listings[0])
    for expected in ("Căn hộ chung cư", "Vườn Xanh Mẫu", "Phường Tân Mỹ", "Quận 7 cũ", "Hồ bơi"):
        assert expected in text


def test_long_description_is_cut_between_words(sample):
    item = replace(sample.listings[0], description="nhà đẹp " * 1000)
    text = search_text(item).removeprefix(heading(item) + "\n")
    assert len(text) <= MAX_DESCRIPTION
    assert text.endswith(("nhà", "đẹp"))


def test_cache_avoids_repeated_work(embedder, tmp_path):
    cache = tmp_path / "build" / "cache.sqlite"
    first = embed_texts({1: "a", 2: "b", 3: "a"}, embedder, cache)
    assert embedder.calls == 2
    assert first[1] == first[3] != first[2]
    assert embed_texts({1: "a", 2: "b"}, embedder, cache) == {1: first[1], 2: first[2]}
    assert embedder.calls == 2
    embedder.model = "other"
    embed_texts({1: "a"}, embedder, cache)
    assert embedder.calls == 3


def ollama(handler, **settings):
    settings = Settings(_env_file=None, postgres_password="x", neo4j_password="x", **settings)
    client = Embedder(settings)
    client._client = httpx.Client(base_url="http://test", transport=httpx.MockTransport(handler))
    return client


@pytest.mark.parametrize(
    ("gpu", "expected"), [(False, {"num_thread": 4, "num_gpu": 0}), (True, {"num_thread": 4})]
)
def test_embedder_uses_the_gpu_only_when_enabled(gpu, expected):
    def handler(request):
        assert json.loads(request.content)["options"] == expected
        return httpx.Response(200, json={"embeddings": [[0.0] * 1024]})

    client = ollama(handler, embedding_threads=4, embedding_gpu=gpu)
    assert len(client.embed(["xin chào"])[0]) == 1024


@pytest.mark.parametrize(
    "response", [httpx.Response(500), httpx.Response(200, json={"embeddings": [[1.0]]})]
)
def test_embedder_reports_failures(response):
    with pytest.raises(EmbeddingError):
        ollama(lambda _: response).embed(["xin chào"])
