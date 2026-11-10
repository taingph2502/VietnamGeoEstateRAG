import hashlib
from pathlib import Path

import pytest

from geoestate.embedding import DIMENSIONS
from geoestate.pipeline.build import transform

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
