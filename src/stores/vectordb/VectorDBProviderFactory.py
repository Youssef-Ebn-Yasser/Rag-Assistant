from .providers import QdrantDBProvider
from .VectorDBEnums import VectorDBEnums
from controllers.BaseController import BaseController
from sqlalchemy.orm import sessionmaker

class VectorDBProviderFactory:
    def __init__(self, config, db_client: sessionmaker=None):
        self.config = config
        self.base_controller = BaseController()
        self.db_client = db_client

    def create(self, provider: str):
        if provider == VectorDBEnums.QDRANT.value:
            qdrant_db_client = self.base_controller.get_database_path(db_name=self.config.VECTOR_DB_PATH)

            return QdrantDBProvider(
                db_client=qdrant_db_client,
                distance_method=self.config.VECTOR_DB_DISTANCE_METHOD,
                default_vector_size=self.config.EMBEDDING_MODEL_SIZE,
                index_threshold=self.config.VECTOR_DB_PGVEC_INDEX_THRESHOLD,
            )
        
        if provider == VectorDBEnums.PGVECTOR.value:
            try:
                from .providers import PGVectorProvider
                return PGVectorProvider(
                    db_client=self.db_client,
                    distance_method=self.config.VECTOR_DB_DISTANCE_METHOD,
                    default_vector_size=self.config.EMBEDDING_MODEL_SIZE,
                    index_threshold=self.config.VECTOR_DB_PGVEC_INDEX_THRESHOLD,
                )
            except ImportError:
                raise NotImplementedError("PGVectorProvider is not implemented yet.")
        
        return None
