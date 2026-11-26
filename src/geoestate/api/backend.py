"""Các dịch vụ API dùng chung giữa các yêu cầu."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

import neo4j
import psycopg

from geoestate.config import Settings
from geoestate.domain.places import PlaceDirectory
from geoestate.embedding import Embedder, EmbeddingError
from geoestate.graph import open_graph
from geoestate.search.entities import EntityIndex
from geoestate.search.graph import GraphError, GraphSearch
from geoestate.search.service import SearchService

# Đủ cho CPU tải model lần đầu; quá lâu thì bỏ nhánh vector thay vì để người dùng chờ.
_EMBEDDING_TIMEOUT = 30.0


class Backend:
    """Mỗi yêu cầu mở một kết nối PostgreSQL riêng, nên API tự hồi phục khi database bật lại."""

    def __init__(
        self,
        settings: Settings,
        embedder: Embedder | None = None,
        driver: neo4j.Driver | None = None,
    ):
        self._dsn = settings.postgres_dsn
        self._embedder = embedder or Embedder(settings, timeout=_EMBEDDING_TIMEOUT)
        self._driver = driver or open_graph(settings)
        self.directory = PlaceDirectory.load(settings.data_dir / "reference" / "hcmc_wards.json")
        self._entities: tuple[datetime, EntityIndex] | None = None

    def close(self) -> None:
        self._driver.close()

    @contextmanager
    def service(self) -> Iterator[SearchService]:
        """Dịch vụ tìm kiếm trên bản dữ liệu đang có.

        Raises:
            psycopg.Error: PostgreSQL đang tắt hoặc chưa có dữ liệu.
        """
        with psycopg.connect(self._dsn, autocommit=True) as connection:
            yield SearchService(
                connection,
                self._embedder,
                self.directory,
                graph=GraphSearch(self._driver, connection),
                entities=self._entity_index(connection),
            )

    def _entity_index(self, connection: psycopg.Connection) -> EntityIndex:
        """Chỉ mục tên, đọc lại khi dữ liệu được dựng lại lúc API đang chạy."""
        built_at = connection.execute("SELECT built_at FROM build_info").fetchone()[0]
        cached = self._entities
        if cached is None or cached[0] != built_at:
            cached = built_at, EntityIndex.load(connection, self.directory)
            self._entities = cached
        return cached[1]

    def status(self) -> dict[str, bool]:
        """Thành phần nào đang dùng được."""
        status = {"postgres": False, "graph": False, "embedding": False}
        try:
            with psycopg.connect(self._dsn, autocommit=True) as connection:
                connection.execute("SELECT input_hash FROM build_info").fetchone()
                status["postgres"] = True
                GraphSearch(self._driver, connection).check()
                status["graph"] = True
        except (psycopg.Error, GraphError):
            pass
        try:
            self._embedder.version()
            status["embedding"] = True
        except EmbeddingError:
            pass
        return status
