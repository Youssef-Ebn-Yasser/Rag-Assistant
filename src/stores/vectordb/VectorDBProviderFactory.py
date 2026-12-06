from controllers.BaseController import BaseController

from .providers import QdrantDBProvider
from .VectorDBEnums import VectorDBEnums


class VectorDBProviderFactory:
    def __init__(self, config, db_client=None):
        self.config = config
        self.base_controller = BaseController()
        self.db_client = db_client

    def create(self, provider: str):
        provider_name = (provider or "").strip().upper()

        if provider_name == VectorDBEnums.QDRANT.value:
            qdrant_path = None
            if not self.config.VECTOR_DB_URL:
                if self.config.VECTOR_DB_PATH == ":memory:":
                    qdrant_path = ":memory:"
                else:
                    qdrant_path = self.base_controller.get_database_path(db_name=self.config.VECTOR_DB_PATH)

            return QdrantDBProvider(
                db_client=qdrant_path,
                url=self.config.VECTOR_DB_URL,
                api_key=self.config.VECTOR_DB_API_KEY,
                distance_method=self.config.VECTOR_DB_DISTANCE_METHOD,
                default_vector_size=self.config.EMBEDDING_MODEL_SIZE,
                index_threshold=self.config.VECTOR_DB_PGVEC_INDEX_THRESHOLD,
            )

        if provider_name == VectorDBEnums.PGVECTOR.value:
            raise NotImplementedError(
                "PGVectorProvider is planned for a future release and is not yet implemented. "
                "Set VECTOR_DB_BACKEND=QDRANT."
            )

        return None
