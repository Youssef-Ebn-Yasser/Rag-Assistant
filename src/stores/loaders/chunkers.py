from enum import Enum
from typing import List

from langchain_text_splitters import RecursiveCharacterTextSplitter

from .document_loaders import DocumentSegment


class ChunkingStrategyEnum(Enum):
    RECURSIVE = "recursive"
    CHARACTER = "character"
    TOKEN = "token"


class ChunkingFactory:
    """Configurable text chunker supporting recursive, character, and token-aware splitting."""

    @staticmethod
    def split(
        segments: List[DocumentSegment],
        strategy: str = "recursive",
        chunk_size: int = 500,
        overlap_size: int = 50,
    ) -> List[DocumentSegment]:
        if not segments:
            return []

        normalized = (strategy or ChunkingStrategyEnum.RECURSIVE.value).strip().lower()
        safe_overlap = min(max(0, overlap_size), max(0, chunk_size - 1))

        if normalized == ChunkingStrategyEnum.CHARACTER.value:
            splitter = RecursiveCharacterTextSplitter(
                separators=[""],
                chunk_size=chunk_size,
                chunk_overlap=safe_overlap,
                length_function=len,
            )
        elif normalized == ChunkingStrategyEnum.TOKEN.value:
            try:
                splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
                    chunk_size=chunk_size,
                    chunk_overlap=safe_overlap,
                )
            except Exception:
                # Fallback if tiktoken is unavailable: ~4 chars per token heuristic
                splitter = RecursiveCharacterTextSplitter(
                    chunk_size=chunk_size * 4,
                    chunk_overlap=safe_overlap * 4,
                    length_function=len,
                )
        else:
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=chunk_size,
                chunk_overlap=safe_overlap,
                length_function=len,
            )

        texts = [seg.page_content for seg in segments]
        metadatas = [seg.metadata for seg in segments]
        docs = splitter.create_documents(texts, metadatas=metadatas)

        return [
            DocumentSegment(page_content=doc.page_content, metadata=dict(doc.metadata or {}))
            for doc in docs
            if doc.page_content and doc.page_content.strip()
        ]
