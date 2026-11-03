"""Toàn bộ biến môi trường của dự án. Không nơi nào khác đọc trực tiếp môi trường."""

from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Mỗi trường là một biến môi trường cùng tên viết hoa; mặc định khớp `.env.example`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 55432
    postgres_db: str = "geoestate"
    postgres_user: str = "geoestate"
    postgres_password: SecretStr

    neo4j_host: str = "127.0.0.1"
    neo4j_port: int = 57687
    neo4j_password: SecretStr

    embedding_host: str = "127.0.0.1"
    embedding_port: int = 51434
    embedding_model: str = "qwen3-embedding:0.6b"

    data_dir: Path = Path("data")
    data_date: date = date(2026, 10, 4)

    @property
    def neo4j_uri(self) -> str:
        return f"bolt://{self.neo4j_host}:{self.neo4j_port}"

    @property
    def embedding_url(self) -> str:
        return f"http://{self.embedding_host}:{self.embedding_port}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
