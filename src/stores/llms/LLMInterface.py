from abc import ABC, abstractmethod
from typing import Iterator, List, Optional


class LLMInterface(ABC):
    @abstractmethod
    def set_generation_model(self, model_id: str):
        pass

    @abstractmethod
    def set_embedding_model(self, model_id: str, embedding_size: int):
        pass

    @abstractmethod
    def generate_text(
        self,
        prompt: str,
        chat_history: Optional[List[dict]] = None,
        max_output_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> Optional[str]:
        pass

    def generate_text_stream(
        self,
        prompt: str,
        chat_history: Optional[List[dict]] = None,
        max_output_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> Iterator[str]:
        """Default streaming fallback yielding the full generated response."""
        result = self.generate_text(
            prompt=prompt,
            chat_history=chat_history,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
        )
        if result:
            yield result

    @abstractmethod
    def embed_text(self, text: str, document_type: Optional[str] = None) -> Optional[List[float]]:
        """Embed a single text string and return a single 1D float vector."""
        pass

    @abstractmethod
    def embed_batch(
        self, texts: List[str], document_type: Optional[str] = None
    ) -> Optional[List[List[float]]]:
        """Embed a list of text strings and return one 1D vector per input text."""
        pass

    @abstractmethod
    def construct_prompt(self, prompt: str, role: str) -> dict:
        pass
