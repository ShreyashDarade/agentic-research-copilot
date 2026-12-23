"""Application settings, read from environment variables or a local .env file."""

from functools import lru_cache
from typing import Literal, Self

from cryptography.fernet import Fernet
from pydantic import PostgresDsn, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    environment: Literal["local", "production"] = "local"
    api_host: str = "127.0.0.1"
    api_port: int = 8000

    # HTTP Basic sign-in for the API and dashboard. Mandatory in production.
    auth_username: str | None = None
    auth_password: SecretStr | None = None
    create_run_rate_limit: str = "10/minute"

    # Encrypts the LLM provider API keys that are stored in PostgreSQL.
    encryption_key: SecretStr

    database_url: PostgresDsn
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "research_evidence"

    dense_embedding_model: str = "BAAI/bge-small-en-v1.5"
    sparse_embedding_model: str = "Qdrant/bm25"
    evidence_per_question: int = 4

    # Shared by all research agents of one run.
    max_searches_per_run: int = 10
    max_sources_per_run: int = 8
    source_research_timeout_seconds: float = 240.0

    page_fetch_timeout_seconds: float = 20.0
    page_fetch_max_bytes: int = 15_000_000

    worker_concurrency: int = 2

    @field_validator("encryption_key")
    @classmethod
    def require_fernet_key(cls, value: SecretStr) -> SecretStr:
        Fernet(value.get_secret_value())
        return value

    @model_validator(mode="after")
    def require_complete_sign_in(self) -> Self:
        if (self.auth_username is None) != (self.auth_password is None):
            raise ValueError("Set AUTH_USERNAME and AUTH_PASSWORD together")
        if self.environment == "production" and self.auth_password is None:
            raise ValueError("ENVIRONMENT=production requires AUTH_USERNAME and AUTH_PASSWORD")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
