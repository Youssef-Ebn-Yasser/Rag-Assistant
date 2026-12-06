import logging
import uuid
from typing import Any, Dict, List, Optional

from qdrant_client import QdrantClient, models

from models.db_schemes import RetrievedDocument

from ..VectorDBEnums import DistanceMethodEnums
from ..VectorDBInterface import VectorDBInterface


class QdrantDBProvider(VectorDBInterface):
    def __init__(
        self,
        db_client: Optional[str] = None,
        url: Optional[str] = None,
        api_key: Optional[str] = None,
        default_vector_size: int = 1536,
        distance_method: Optional[str] = "cosine",
        index_threshold: int = 100,
    ):
        self.client: Optional[QdrantClient] = None
        self.db_client = db_client
        self.url = url
        self.api_key = api_key
        self.default_vector_size = default_vector_size

        method = (distance_method or DistanceMethodEnums.COSINE.value).strip().lower()
        if method == DistanceMethodEnums.DOT.value:
            self.distance_method = models.Distance.DOT
        else:
            self.distance_method = models.Distance.COSINE

        self.logger = logging.getLogger("uvicorn")

    def connect(self):
        if self.url:
            self.client = QdrantClient(url=self.url, api_key=self.api_key)
        elif self.db_client == ":memory:":
            self.client = QdrantClient(location=":memory:")
        else:
            self.client = QdrantClient(path=self.db_client)

    def disconnect(self):
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass
        self.client = None

    def health_check(self) -> bool:
        if not self.client:
            return False
        try:
            self.client.get_collections()
            return True
        except Exception:
            return False

    def is_collection_existed(self, collection_name: str) -> bool:
        if not self.client:
            return False
        return bool(self.client.collection_exists(collection_name=collection_name))

    def list_all_collections(self) -> List:
        if not self.client:
            return []
        return self.client.get_collections().collections

    def get_collection_info(self, collection_name: str) -> Optional[dict]:
        if not self.client or not self.is_collection_existed(collection_name):
            return None
        info = self.client.get_collection(collection_name=collection_name)
        return info.model_dump() if hasattr(info, "model_dump") else dict(info)

    def delete_collection(self, collection_name: str):
        if self.client and self.is_collection_existed(collection_name):
            self.logger.info(f"Deleting collection: {collection_name}")
            return self.client.delete_collection(collection_name=collection_name)
        return False

    def create_collection(
        self,
        collection_name: str,
        embedding_size: int,
        do_reset: bool = False,
    ):
        if not self.client:
            return False

        if do_reset:
            self.delete_collection(collection_name=collection_name)

        if not self.is_collection_existed(collection_name):
            self.logger.info(f"Creating new Qdrant collection: {collection_name}")
            self.client.create_collection(
                collection_name=collection_name,
                vectors_config=models.VectorParams(
                    size=embedding_size,
                    distance=self.distance_method,
                ),
            )
            return True

        return False

    @staticmethod
    def _normalize_point_id(record_id: Any):
        if isinstance(record_id, int):
            return record_id
        if record_id is None:
            return str(uuid.uuid4())
        # Deterministic UUIDv5 for Mongo ObjectId / string chunk IDs
        return str(uuid.uuid5(uuid.NAMESPACE_OID, str(record_id)))

    @staticmethod
    def _build_filter(filters: Optional[Dict[str, Any]]) -> Optional[models.Filter]:
        if not filters:
            return None
        conditions = []
        for key, value in filters.items():
            if value is None:
                continue
            # Support filtering on top-level payload keys or nested metadata.<key>
            field_key = key if key in ("document_id", "chunk_id", "filename", "page_number") else f"metadata.{key}"
            if isinstance(value, list):
                conditions.append(
                    models.FieldCondition(key=field_key, match=models.MatchAny(any=value))
                )
            else:
                conditions.append(
                    models.FieldCondition(key=field_key, match=models.MatchValue(value=value))
                )
        return models.Filter(must=conditions) if conditions else None

    def insert_one(
        self,
        collection_name: str,
        text: str,
        vector: list,
        metadata: dict = None,
        record_id=None,
    ):
        return self.insert_many(
            collection_name=collection_name,
            texts=[text],
            vectors=[vector],
            metadata=[metadata],
            record_ids=[record_id],
            batch_size=1,
        )

    def insert_many(
        self,
        collection_name: str,
        texts: list,
        vectors: list,
        metadata: list = None,
        record_ids: list = None,
        batch_size: int = 50,
    ):
        if not self.client or not self.is_collection_existed(collection_name):
            self.logger.error(f"Cannot insert into missing collection: {collection_name}")
            return False

        if not texts or not vectors or len(texts) != len(vectors):
            self.logger.error("Texts and vectors must be non-empty and equal length")
            return False

        if metadata is None:
            metadata = [{} for _ in texts]
        if record_ids is None:
            record_ids = list(range(len(texts)))

        for i in range(0, len(texts), batch_size):
            batch_end = i + batch_size
            points = []
            for idx in range(i, min(batch_end, len(texts))):
                meta = metadata[idx] or {}
                raw_id = record_ids[idx]
                payload = {
                    "text": texts[idx],
                    "metadata": meta,
                    "chunk_id": str(raw_id) if raw_id is not None else None,
                    "document_id": meta.get("document_id"),
                    "filename": meta.get("filename") or meta.get("source"),
                    "page_number": meta.get("page_number") if meta.get("page_number") is not None else meta.get("page"),
                }
                points.append(
                    models.PointStruct(
                        id=self._normalize_point_id(raw_id),
                        vector=vectors[idx],
                        payload=payload,
                    )
                )

            try:
                self.client.upsert(collection_name=collection_name, points=points)
            except Exception as exc:
                self.logger.error(f"Error while upserting batch to Qdrant: {exc}")
                return False

        return True

    def delete_by_filter(self, collection_name: str, filters: Dict[str, Any]) -> bool:
        if not self.client or not self.is_collection_existed(collection_name):
            return False
        qdrant_filter = self._build_filter(filters)
        if not qdrant_filter:
            return False
        try:
            self.client.delete(
                collection_name=collection_name,
                points_selector=models.FilterSelector(filter=qdrant_filter),
            )
            return True
        except Exception as exc:
            self.logger.error(f"Error deleting vectors by filter: {exc}")
            return False

    def search_by_vector(
        self,
        collection_name: str,
        vector: list,
        limit: int = 5,
        min_score: Optional[float] = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievedDocument]:
        if not self.client or not self.is_collection_existed(collection_name):
            return []

        qdrant_filter = self._build_filter(filters)
        try:
            results = self.client.search(
                collection_name=collection_name,
                query_vector=vector,
                query_filter=qdrant_filter,
                limit=limit,
                score_threshold=min_score,
            )
        except Exception as exc:
            self.logger.error(f"Error searching Qdrant collection {collection_name}: {exc}")
            return []

        if not results:
            return []

        documents: List[RetrievedDocument] = []
        for result in results:
            payload = result.payload or {}
            meta = payload.get("metadata") or {}
            page_raw = payload.get("page_number")
            if page_raw is None:
                page_raw = meta.get("page_number")
            if page_raw is None and isinstance(meta.get("page"), int):
                page_raw = meta["page"] + 1
            page_number = int(page_raw) if isinstance(page_raw, int) else None
            documents.append(
                RetrievedDocument(
                    score=float(result.score),
                    text=payload.get("text", ""),
                    metadata=meta,
                    chunk_id=payload.get("chunk_id"),
                    document_id=payload.get("document_id") or meta.get("document_id"),
                    filename=payload.get("filename") or meta.get("filename") or meta.get("source"),
                    page_number=page_number,
                )
            )
        return documents
