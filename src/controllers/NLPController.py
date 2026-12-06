from typing import Any, Dict, Iterator, List, Optional, Tuple

from models.db_schemes import DataChunk, Project, RetrievedDocument
from stores.llms.LLMEnums import DocumentTypeEnum

from .BaseController import BaseController


class NLPController(BaseController):
    def __init__(self, vectordb_client, generation_client, embedding_client, template_parser):
        super().__init__()
        self.vectordb_client = vectordb_client
        self.generation_client = generation_client
        self.embedding_client = embedding_client
        self.template_parser = template_parser

    def create_collection_name(self, project_id: str, tenant_id: str = "default") -> str:
        if tenant_id and tenant_id != "default":
            return f"collection_{tenant_id}_{project_id}".strip()
        return f"collection_{project_id}".strip()

    def reset_vector_db_collection(self, project: Project) -> bool:
        collection_name = self.create_collection_name(
            project_id=project.project_id,
            tenant_id=project.tenant_id,
        )
        return bool(self.vectordb_client.delete_collection(collection_name=collection_name))

    def delete_document_vectors(self, project: Project, document_id: str) -> bool:
        collection_name = self.create_collection_name(
            project_id=project.project_id,
            tenant_id=project.tenant_id,
        )
        return self.vectordb_client.delete_by_filter(
            collection_name=collection_name,
            filters={"document_id": str(document_id)},
        )

    def get_vector_db_collection_info(self, project: Project) -> Optional[Dict[str, Any]]:
        collection_name = self.create_collection_name(
            project_id=project.project_id,
            tenant_id=project.tenant_id,
        )
        return self.vectordb_client.get_collection_info(collection_name=collection_name)

    def index_into_vector_db(
        self,
        project: Project,
        chunks: List[DataChunk],
        chunks_ids: List[Any],
        do_reset: bool = False,
    ) -> bool:
        if not self.embedding_client or not self.vectordb_client:
            return False

        collection_name = self.create_collection_name(
            project_id=project.project_id,
            tenant_id=project.tenant_id,
        )

        if not chunks:
            if do_reset:
                self.vectordb_client.create_collection(
                    collection_name=collection_name,
                    embedding_size=self.embedding_client.embedding_size,
                    do_reset=True,
                )
            return True

        texts = [c.chunk_text for c in chunks]
        metadata = []
        for c in chunks:
            meta = dict(c.chunk_metadata or {})
            if c.chunk_asset_id and "document_id" not in meta:
                meta["document_id"] = str(c.chunk_asset_id)
            if c.chunk_order is not None:
                meta["chunk_order"] = c.chunk_order
            metadata.append(meta)

        vectors = self.embedding_client.embed_batch(
            texts=texts,
            document_type=DocumentTypeEnum.DOCUMENT.value,
        )
        if not vectors or len(vectors) != len(texts):
            return False

        # Validate vector dimensions against existing collection if one already exists
        expected_size = self.embedding_client.embedding_size
        if vectors and expected_size and len(vectors[0]) != expected_size:
            return False

        self.vectordb_client.create_collection(
            collection_name=collection_name,
            embedding_size=len(vectors[0]) if vectors else expected_size,
            do_reset=do_reset,
        )

        return bool(
            self.vectordb_client.insert_many(
                collection_name=collection_name,
                texts=texts,
                metadata=metadata,
                vectors=vectors,
                record_ids=chunks_ids,
            )
        )

    def search_vector_db_collection(
        self,
        project: Project,
        text: str,
        limit: int = 5,
        min_score: Optional[float] = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> Optional[List[RetrievedDocument]]:
        if not self.embedding_client or not self.vectordb_client:
            return None

        collection_name = self.create_collection_name(
            project_id=project.project_id,
            tenant_id=project.tenant_id,
        )

        vector = self.embedding_client.embed_text(
            text=text,
            document_type=DocumentTypeEnum.QUERY.value,
        )
        if not vector or not isinstance(vector, list):
            return None

        results = self.vectordb_client.search_by_vector(
            collection_name=collection_name,
            vector=vector,
            limit=limit,
            min_score=min_score,
            filters=filters,
        )
        return results

    def _build_rag_prompts(
        self,
        retrieved_documents: List[RetrievedDocument],
        query: str,
        prior_messages: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[str, List[dict]]:
        system_prompt = self.template_parser.get("rag", "system_prompt")
        documents_prompts = "\n".join(
            self.template_parser.get(
                "rag",
                "document_prompt",
                {"doc_num": idx + 1, "chunk_text": doc.text},
            )
            for idx, doc in enumerate(retrieved_documents)
        )
        footer_prompt = self.template_parser.get("rag", "footer_prompt", {"query": query})

        chat_history = [
            self.generation_client.construct_prompt(
                prompt=system_prompt,
                role=self.generation_client.enums.SYSTEM.value,
            )
        ]

        for msg in prior_messages or []:
            role = msg.get("role")
            content = msg.get("content", "")
            if role == "user":
                mapped_role = self.generation_client.enums.USER.value
            elif role == "assistant":
                mapped_role = self.generation_client.enums.ASSISTANT.value
            else:
                continue
            chat_history.append(self.generation_client.construct_prompt(prompt=content, role=mapped_role))

        full_prompt = "\n\n".join([documents_prompts, footer_prompt])
        return full_prompt, chat_history

    def answer_rag_question(
        self,
        project: Project,
        query: str,
        limit: int = 5,
        min_score: Optional[float] = None,
        filters: Optional[Dict[str, Any]] = None,
        prior_messages: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[Optional[str], Optional[str], Optional[List[dict]], List[RetrievedDocument]]:
        if not self.generation_client:
            return None, None, None, []

        retrieved_documents = self.search_vector_db_collection(
            project=project,
            text=query,
            limit=limit,
            min_score=min_score,
            filters=filters,
        )
        if not retrieved_documents:
            return None, None, None, []

        full_prompt, chat_history = self._build_rag_prompts(
            retrieved_documents=retrieved_documents,
            query=query,
            prior_messages=prior_messages,
        )

        answer = self.generation_client.generate_text(
            prompt=full_prompt,
            chat_history=chat_history,
        )
        return answer, full_prompt, chat_history, retrieved_documents

    def answer_rag_question_stream(
        self,
        project: Project,
        query: str,
        limit: int = 5,
        min_score: Optional[float] = None,
        filters: Optional[Dict[str, Any]] = None,
        prior_messages: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[Optional[Iterator[str]], List[RetrievedDocument]]:
        if not self.generation_client:
            return None, []

        retrieved_documents = self.search_vector_db_collection(
            project=project,
            text=query,
            limit=limit,
            min_score=min_score,
            filters=filters,
        )
        if not retrieved_documents:
            return None, []

        full_prompt, chat_history = self._build_rag_prompts(
            retrieved_documents=retrieved_documents,
            query=query,
            prior_messages=prior_messages,
        )

        token_iter = self.generation_client.generate_text_stream(
            prompt=full_prompt,
            chat_history=chat_history,
        )
        return token_iter, retrieved_documents
