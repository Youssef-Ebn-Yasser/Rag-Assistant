import pytest
from fastapi.testclient import TestClient

from controllers.BaseController import BaseController
from helpers.config import Settings
from main import create_app
from models.BaseDataModel import BaseDataModel
from stores.llms.templates.template_parser import TemplateParser
from stores.vectordb.providers.QdrantDBProvider import QdrantDBProvider

from .fakes import FakeLLMClient, FakeMongoClient


@pytest.fixture()
def isolated_app(tmp_path, monkeypatch):
    """Create an isolated FastAPI app with fake Mongo, in-memory Qdrant, and temp file storage."""
    BaseDataModel._initialized_collections.clear()

    files_dir = tmp_path / "assets" / "files"
    db_dir = tmp_path / "assets" / "database"
    files_dir.mkdir(parents=True, exist_ok=True)
    db_dir.mkdir(parents=True, exist_ok=True)

    # Redirect BaseController storage directories to tmp_path so real dev data is untouched
    orig_init = BaseController.__init__

    def patched_init(self, *args, **kwargs):
        orig_init(self, *args, **kwargs)
        self.files_dir = str(files_dir)
        self.database_dir = str(db_dir)

    monkeypatch.setattr(BaseController, "__init__", patched_init)

    settings = Settings(
        APP_NAME="rag-platform-test",
        APP_VERSION="1.0.0-test",
        AUTH_ENABLED=True,
        API_KEYS="tenant-a-key:tenant_a,tenant-b-key:tenant_b",
        RATE_LIMIT_ENABLED=False,
        EMBEDDING_MODEL_SIZE=8,
        VECTOR_DB_BACKEND="QDRANT",
        VECTOR_DB_PATH=":memory:",
        VECTOR_DB_URL=None,
        FILE_MAX_SIZE=1,
    )

    app = create_app(custom_settings=settings)
    mongo_conn = FakeMongoClient()
    llm_client = FakeLLMClient(embedding_size=8)
    vectordb_client = QdrantDBProvider(db_client=":memory:", default_vector_size=8, distance_method="cosine")
    vectordb_client.connect()

    app.mongo_conn = mongo_conn
    app.db_client = mongo_conn[settings.mongo_database_name]
    app.generation_client = llm_client
    app.embedding_client = llm_client
    app.vectordb_client = vectordb_client
    app.template_parser = TemplateParser(language="en", default_language="en")

    with TestClient(app) as client:
        yield client, app, llm_client, vectordb_client
