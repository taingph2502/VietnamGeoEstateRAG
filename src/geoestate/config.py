"""Toàn bộ biến môi trường của dự án. Không nơi nào khác đọc trực tiếp môi trường."""

from datetime import date
from functools import lru_cache
from pathlib import Path

from psycopg.conninfo import make_conninfo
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
    embedding_threads: int = 4
    embedding_gpu: bool = False

    # Chỉ cho lệnh `geoestate chat`. API luôn dùng khóa người dùng gửi kèm yêu cầu.
    llm_provider: str = "gemini"
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")

    data_dir: Path = Path("data")
    data_date: date = date(2026, 10, 4)

    @property
    def postgres_dsn(self) -> str:
        """Chuỗi kết nối có mật khẩu: không ghi vào log."""
        return make_conninfo(
            host=self.postgres_host,
            port=self.postgres_port,
            dbname=self.postgres_db,
            user=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            connect_timeout=5,
        )

    @property
    def neo4j_uri(self) -> str:
        return f"bolt://{self.neo4j_host}:{self.neo4j_port}"

    @property
    def embedding_url(self) -> str:
        return f"http://{self.embedding_host}:{self.embedding_port}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
