"""Gọi model embedding qua Ollama. Tin và câu hỏi dùng chung một model."""

from collections.abc import Sequence

import httpx

from geoestate.config import Settings

DIMENSIONS = 1024


class EmbeddingError(Exception):
    """Ollama không phản hồi hoặc trả về vector không hợp lệ."""


class Embedder:
    def __init__(self, settings: Settings, timeout: float = 300.0):
        self.model = settings.embedding_model
        self._options = {"num_thread": settings.embedding_threads}
        if not settings.embedding_gpu:
            # Không để Ollama tự dùng GPU: GPU có thể đang dành cho việc khác.
            self._options["num_gpu"] = 0
        self._client = httpx.Client(base_url=settings.embedding_url, timeout=timeout)

    def pull(self) -> None:
        """Tải model về Ollama nếu chưa có."""
        try:
            if self._client.post("/api/show", json={"model": self.model}).is_success:
                return
            response = self._client.post(
                "/api/pull", json={"model": self.model, "stream": False}, timeout=None
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise EmbeddingError(f"Không tải được model {self.model}: {error}") from error

    def version(self) -> str:
        """Mã băm của model đang có trong Ollama, để báo cáo ghi đúng thứ đã đo."""
        try:
            response = self._client.get("/api/tags")
            response.raise_for_status()
            models = {m["name"]: m["digest"] for m in response.json()["models"]}
            return models[self.model][:12]
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise EmbeddingError(f"Không đọc được phiên bản {self.model}: {error}") from error

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Vector độ dài 1 cho từng văn bản, cùng thứ tự."""
        try:
            response = self._client.post(
                "/api/embed",
                json={
                    "model": self.model,
                    "input": list(texts),
                    "options": self._options,
                },
            )
            response.raise_for_status()
            vectors = response.json()["embeddings"]
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise EmbeddingError(f"Không tạo được embedding: {error}") from error
        if len(vectors) != len(texts) or any(len(v) != DIMENSIONS for v in vectors):
            raise EmbeddingError(f"Model {self.model} không trả về vector {DIMENSIONS} chiều")
        return vectors
