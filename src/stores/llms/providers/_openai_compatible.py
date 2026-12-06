from typing import Iterator, List, Optional

from openai import OpenAI

from ..LLMInterface import LLMInterface


class OpenAICompatibleProvider(LLMInterface):
    """Shared base implementation for OpenAI and OpenAI-compatible providers (e.g., OpenRouter)."""

    provider_name = "OpenAI-Compatible"

    def __init__(
        self,
        api_key: Optional[str],
        api_url: Optional[str] = None,
        default_input_max_characters: int = 4000,
        default_generation_max_output_tokens: int = 512,
        default_generation_temperature: float = 0.1,
        timeout_seconds: float = 60.0,
        enums=None,
        logger=None,
    ):
        self.api_key = api_key
        self.api_url = api_url
        self.default_input_max_characters = default_input_max_characters
        self.default_generation_max_output_tokens = default_generation_max_output_tokens
        self.default_generation_temperature = default_generation_temperature
        self.timeout_seconds = timeout_seconds

        self.generation_model_id: Optional[str] = None
        self.embedding_model_id: Optional[str] = None
        self.embedding_size: Optional[int] = None

        self.enums = enums
        self.logger = logger

        self.client = (
            OpenAI(
                api_key=self.api_key,
                base_url=self.api_url if self.api_url and len(self.api_url) else None,
                timeout=self.timeout_seconds,
            )
            if self.api_key
            else None
        )

    def set_generation_model(self, model_id: str):
        self.generation_model_id = model_id

    def set_embedding_model(self, model_id: str, embedding_size: int):
        self.embedding_model_id = model_id
        self.embedding_size = embedding_size

    def process_text(self, text: str) -> str:
        if not text:
            return ""
        return text[: self.default_input_max_characters].strip()

    def _build_messages(self, prompt: str, chat_history: Optional[List[dict]]) -> List[dict]:
        messages = [dict(msg) for msg in (chat_history or [])]
        messages.append(
            self.construct_prompt(
                prompt=self.process_text(prompt),
                role=self.enums.USER.value,
            )
        )
        return messages

    def generate_text(
        self,
        prompt: str,
        chat_history: Optional[List[dict]] = None,
        max_output_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> Optional[str]:
        if not self.client:
            self.logger.error(f"{self.provider_name} client is not configured (missing API key)")
            return None
        if not self.generation_model_id:
            self.logger.error(f"Generation model for {self.provider_name} was not set")
            return None

        tokens = max_output_tokens if max_output_tokens is not None else self.default_generation_max_output_tokens
        temp = temperature if temperature is not None else self.default_generation_temperature
        messages = self._build_messages(prompt, chat_history)

        try:
            response = self.client.chat.completions.create(
                model=self.generation_model_id,
                messages=messages,
                max_tokens=tokens,
                temperature=temp,
            )
        except Exception as exc:
            self.logger.error(f"{self.provider_name} generation request failed: {type(exc).__name__}")
            return None

        if not response or not response.choices or not response.choices[0].message:
            self.logger.error(f"Empty response while generating text with {self.provider_name}")
            return None

        return response.choices[0].message.content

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
        messages = self._build_messages(prompt, chat_history)

        try:
            stream = self.client.chat.completions.create(
                model=self.generation_model_id,
                messages=messages,
                max_tokens=tokens,
                temperature=temp,
                stream=True,
            )
            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as exc:
            self.logger.error(f"{self.provider_name} streaming request failed: {type(exc).__name__}")
            return

    def embed_batch(
        self, texts: List[str], document_type: Optional[str] = None
    ) -> Optional[List[List[float]]]:
        if not self.client:
            self.logger.error(f"{self.provider_name} client is not configured (missing API key)")
            return None
        if not self.embedding_model_id:
            self.logger.error(f"Embedding model for {self.provider_name} was not set")
            return None
        if not texts:
            return []

        processed = [self.process_text(t) for t in texts]
        try:
            response = self.client.embeddings.create(
                model=self.embedding_model_id,
                input=processed,
            )
        except Exception as exc:
            self.logger.error(f"{self.provider_name} embedding request failed: {type(exc).__name__}")
            return None

        if not response or not response.data:
            self.logger.error(f"Empty embedding response from {self.provider_name}")
            return None

        vectors = [rec.embedding for rec in response.data]
        if len(vectors) != len(processed):
            self.logger.error(
                f"{self.provider_name} returned {len(vectors)} embeddings for {len(processed)} inputs"
            )
            return None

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
            "content": prompt,
        }
