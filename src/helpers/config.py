from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_SRC_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT_DIR = BASE_SRC_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT_DIR / ".env"), str(BASE_SRC_DIR / ".env")),
        extra="ignore",
    )

    APP_NAME: str = "rag-platform"
    APP_VERSION: str = "1.0.0"

    # File upload & processing
    FILE_ALLOWED_TYPES: List[str] = [
        "text/plain",
        "application/pdf",
        "text/markdown",
        "text/csv",
        "text/html",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ]
    FILE_MAX_SIZE: int = 25  # MB
    FILE_DEFAULT_CHUNK_SIZE: int = 512000  # bytes per stream read

    DEFAULT_CHUNK_SIZE: int = 500
    DEFAULT_CHUNK_OVERLAP: int = 50

    # Languages
    PRIMARY_LANG: str = "en"
    DEFAULT_LANG: str = "en"

    # Security & multi-tenancy
    AUTH_ENABLED: bool = True
    API_KEYS: str = ""
    CORS_ORIGINS: List[str] = ["*"]
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS: int = 120
    RATE_LIMIT_WINDOW_SECONDS: int = 60

    # MongoDB config
    MONGODB_URL: Optional[str] = None
    MONGODB_DATABASE: Optional[str] = None
    MONGO_URL: Optional[str] = "mongodb://localhost:27017"
    MONGO_DB_NAME: Optional[str] = "rag_platform"

    # LLM & Embedding config
    GENERATION_BACKEND: str = "OPENAI"
    EMBEDDING_BACKEND: str = "OPENAI"

    OPENAI_API_KEY: Optional[str] = None
    OPENAI_API_URL: Optional[str] = None
    COHERE_API_KEY: Optional[str] = None
    OPENROUTER_API_KEY: Optional[str] = None
    OPENROUTER_API_URL: Optional[str] = "https://openrouter.ai/api/v1"

    GENERATION_MODEL_ID: Optional[str] = "gpt-4o-mini"
    EMBEDDING_MODEL_ID: Optional[str] = "text-embedding-3-small"
    EMBEDDING_MODEL_SIZE: int = 1536

    # Correct names + backward-compatible fallback for legacy typo env vars
    INPUT_DEFAULT_MAX_CHARACTERS: Optional[int] = None
    GENERATION_DEFAULT_MAX_TOKENS: Optional[int] = None
    GENERATION_DEFAULT_TEMPERATURE: Optional[float] = None
    INPUT_DAFAULT_MAX_CHARACTERS: Optional[int] = 4000
    GENERATION_DAFAULT_MAX_TOKENS: Optional[int] = 512
    GENERATION_DAFAULT_TEMPERATURE: Optional[float] = 0.1

    LLM_TIMEOUT_SECONDS: float = 60.0
    DEFAULT_HISTORY_LIMIT: int = 10

    # Vector DB config (QDRANT supported; PGVECTOR planned)
    VECTOR_DB_BACKEND: str = "QDRANT"
    VECTOR_DB_URL: Optional[str] = None
    VECTOR_DB_API_KEY: Optional[str] = None
    VECTOR_DB_PATH: str = "qdrant_db"
    VECTOR_DB_DISTANCE_METHOD: str = "cosine"
    VECTOR_DB_PGVEC_INDEX_THRESHOLD: Optional[int] = 100

    # Planned Postgres settings (not active until PGVectorProvider is implemented)
    POSTGRES_USERNAME: Optional[str] = None
    POSTGRES_PASSWORD: Optional[str] = None
    POSTGRES_HOST: Optional[str] = None
    POSTGRES_PORT: Optional[int] = None
    POSTGRES_MAIN_DATABASE: Optional[str] = None

    @field_validator("MONGODB_URL", "MONGODB_DATABASE", "VECTOR_DB_URL", "VECTOR_DB_API_KEY", mode="before")
    @classmethod
    def empty_str_to_none(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("VECTOR_DB_PGVEC_INDEX_THRESHOLD", "POSTGRES_PORT", mode="before")
    @classmethod
    def parse_int_empty_str(cls, v: Any) -> Any:
        if v == "" or v is None:
            return None
        return int(v)

    @property
    def mongo_connection_url(self) -> str:
        return self.MONGODB_URL or self.MONGO_URL or "mongodb://localhost:27017"

    @property
    def mongo_database_name(self) -> str:
        return self.MONGODB_DATABASE or self.MONGO_DB_NAME or "rag_platform"

    @property
    def input_max_characters(self) -> int:
        return self.INPUT_DEFAULT_MAX_CHARACTERS or self.INPUT_DAFAULT_MAX_CHARACTERS or 4000

    @property
    def generation_max_tokens(self) -> int:
        return self.GENERATION_DEFAULT_MAX_TOKENS or self.GENERATION_DAFAULT_MAX_TOKENS or 512

    @property
    def generation_temperature(self) -> float:
        if self.GENERATION_DEFAULT_TEMPERATURE is not None:
            return self.GENERATION_DEFAULT_TEMPERATURE
        if self.GENERATION_DAFAULT_TEMPERATURE is not None:
            return self.GENERATION_DAFAULT_TEMPERATURE
        return 0.1

    @property
    def parsed_api_keys(self) -> Dict[str, str]:
        """Parse API_KEYS env string ('key1:tenant1,key2:tenant2') into {key: tenant_id}."""
        mapping: Dict[str, str] = {}
        if not self.API_KEYS:
            return mapping
        for entry in self.API_KEYS.split(","):
            entry = entry.strip()
            if not entry:
                continue
            if ":" in entry:
                key, tenant = entry.split(":", 1)
                key, tenant = key.strip(), tenant.strip()
                if key:
                    mapping[key] = tenant or "default"
            else:
                mapping[entry] = "default"
        return mapping


def get_settings() -> Settings:
    return Settings()
