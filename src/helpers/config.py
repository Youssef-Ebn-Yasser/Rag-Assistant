from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator
from typing import Optional, List, Any

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "rag assistant"
    APP_VERSION: str = "1.0"

    FILE_ALLOWED_TYPES: List[str] = ["text/plain", "application/pdf"]
    FILE_MAX_SIZE: int = 1000
    FILE_DEFAULT_CHUNK_SIZE: int = 512000

    # Mongo DB Config
    MONGODB_URL: Optional[str] = None
    MONGODB_DATABASE: Optional[str] = None
    MONGO_URL: Optional[str] = "mongodb://localhost:27017"
    MONGO_DB_NAME: Optional[str] = "rag"

    # Postgres Config
    POSTGRES_USERNAME: Optional[str] = "postgres"
    POSTGRES_PASSWORD: Optional[str] = "rag-password"
    POSTGRES_HOST: Optional[str] = "localhost"
    POSTGRES_PORT: Optional[int] = 5432
    POSTGRES_MAIN_DATABASE: Optional[str] = "rag"

    # LLM Config
    GENERATION_BACKEND: str = "OPENAI"
    EMBEDDING_BACKEND: str = "COHERE"

    OPENAI_API_KEY: Optional[str] = None
    OPENAI_API_URL: Optional[str] = None
    COHERE_API_KEY: Optional[str] = None

    GENERATION_MODEL_ID: Optional[str] = "gpt-4o-mini"
    EMBEDDING_MODEL_ID: Optional[str] = "embed-multilingual-light-v3.0"
    EMBEDDING_MODEL_SIZE: Optional[int] = 384
    INPUT_DAFAULT_MAX_CHARACTERS: Optional[int] = 1024
    GENERATION_DAFAULT_MAX_TOKENS: Optional[int] = 200
    GENERATION_DAFAULT_TEMPERATURE: Optional[float] = 0.1

    # Vector DB Config
    VECTOR_DB_BACKEND: str = "QDRANT"
    VECTOR_DB_PATH: str = "qdrant_db"
    VECTOR_DB_DISTANCE_METHOD: Optional[str] = "cosine"
    VECTOR_DB_PGVEC_INDEX_THRESHOLD: Optional[int] = 100

    @field_validator("MONGODB_URL", mode="before")
    @classmethod
    def set_mongodb_url(cls, v: Any, info: Any) -> Any:
        return v if v else None

    @field_validator("MONGODB_DATABASE", mode="before")
    @classmethod
    def set_mongodb_database(cls, v: Any, info: Any) -> Any:
        return v if v else None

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
        return self.MONGODB_DATABASE or self.MONGO_DB_NAME or "rag"

def get_settings() -> Settings:
    return Settings()