import logging
from typing import Iterator, List, Optional

import cohere

from ..LLMEnums import CoHereEnums, DocumentTypeEnum
from ..LLMInterface import LLMInterface


class CoHereProvider(LLMInterface):
    def __init__(
        self,
        api_key: Optional[str],
        default_input_max_characters: int = 4000,
        default_generation_max_output_tokens: int = 512,
        default_generation_temperature: float = 0.1,
        timeout_seconds: float = 60.0,
    ):
        self.api_key = api_key
        self.default_input_max_characters = default_input_max_characters
        self.default_generation_max_output_tokens = default_generation_max_output_tokens
        self.default_generation_temperature = default_generation_temperature
        self.timeout_seconds = timeout_seconds

        self.generation_model_id: Optional[str] = None
        self.embedding_model_id: Optional[str] = None
        self.embedding_size: Optional[int] = None

        self.client = cohere.Client(api_key=self.api_key, timeout=self.timeout_seconds) if self.api_key else None
        self.enums = CoHereEnums
        self.logger = logging.getLogger(__name__)

    def set_generation_model(self, model_id: str):
        self.generation_model_id = model_id

    def set_embedding_model(self, model_id: str, embedding_size: int):
        self.embedding_model_id = model_id
        self.embedding_size = embedding_size

    def process_text(self, text: str) -> str:
        if not text:
            return ""
        return text[: self.default_input_max_characters].strip()

    def _cohere_history(self, chat_history: Optional[List[dict]]) -> List[dict]:
        converted = []
        for msg in chat_history or []:
            role = msg.get("role", CoHereEnums.USER.value)
            if role == "system":
                role = CoHereEnums.SYSTEM.value
            elif role == "assistant":
                role = CoHereEnums.ASSISTANT.value
            elif role == "user":
                role = CoHereEnums.USER.value
            text = msg.get("text") if "text" in msg else msg.get("content", "")
            converted.append({"role": role, "text": text})
        return converted

    def generate_text(
        self,
        prompt: str,
        chat_history: Optional[List[dict]] = None,
        max_output_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> Optional[str]:
        if not self.client:
            self.logger.error("Cohere client is not configured (missing API key)")
            return None
        if not self.generation_model_id:
            self.logger.error("Generation model for Cohere was not set")
            return None

        tokens = max_output_tokens if max_output_tokens is not None else self.default_generation_max_output_tokens
        temp = temperature if temperature is not None else self.default_generation_temperature

        try:
            response = self.client.chat(
                model=self.generation_model_id,
                chat_history=self._cohere_history(chat_history),
                message=self.process_text(prompt),
                temperature=temp,
                max_tokens=tokens,
            )
        except Exception as exc:
            self.logger.error(f"Cohere generation request failed: {type(exc).__name__}")
            return None

        if not response or not response.text:
            self.logger.error("Empty response while generating text with Cohere")
            return None

        return response.text

    def generate_text_stream(
        self,
        prompt: str,
        chat_history: Optional[List[dict]] = None,
        max_output_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> Iterator[str]:
        if not self.client or not self.generation_model_id:
            return

        tokens = max_output_tokens if max_output_tokens is not None else self.default_generation_max_output_tokens
        temp = temperature if temperature is not None else self.default_generation_temperature

        try:
            stream = self.client.chat_stream(
                model=self.generation_model_id,
                chat_history=self._cohere_history(chat_history),
                message=self.process_text(prompt),
                temperature=temp,
                max_tokens=tokens,
            )
            for event in stream:
                if getattr(event, "event_type", None) == "text-generation" and getattr(event, "text", None):
                    yield event.text
        except Exception as exc:
            self.logger.error(f"Cohere streaming request failed: {type(exc).__name__}")
            return

    def embed_batch(
        self, texts: List[str], document_type: Optional[str] = None
    ) -> Optional[List[List[float]]]:
        if not self.client:
            self.logger.error("Cohere client is not configured (missing API key)")
            return None
        if not self.embedding_model_id:
            self.logger.error("Embedding model for Cohere was not set")
            return None
        if not texts:
            return []

        input_type = CoHereEnums.DOCUMENT.value
        if document_type in (DocumentTypeEnum.QUERY.value, DocumentTypeEnum.QUERY):
            input_type = CoHereEnums.QUERY.value

        processed = [self.process_text(t) for t in texts]
        try:
            response = self.client.embed(
                model=self.embedding_model_id,
                texts=processed,
                input_type=input_type,
                embedding_types=["float"],
            )
        except Exception as exc:
            self.logger.error(f"Cohere embedding request failed: {type(exc).__name__}")
            return None

        embeddings_obj = getattr(response, "embeddings", None)
        float_vecs = getattr(embeddings_obj, "float", None) or getattr(embeddings_obj, "float_", None)
        if not float_vecs:
            self.logger.error("Empty embedding response from Cohere")
            return None

        vectors = [list(vec) for vec in float_vecs]
        if self.embedding_size and vectors and len(vectors[0]) != self.embedding_size:
            self.logger.error(
                f"Embedding dimension mismatch: expected {self.embedding_size}, got {len(vectors[0])}"
            )
            return None

        return vectors

    def embed_text(self, text: str, document_type: Optional[str] = None) -> Optional[List[float]]:
        vectors = self.embed_batch([text], document_type=document_type)
        if not vectors:
            return None
        return vectors[0]

    def construct_prompt(self, prompt: str, role: str) -> dict:
        return {
            "role": role,
            "text": prompt,
        }
