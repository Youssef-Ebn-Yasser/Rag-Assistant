import logging
from typing import Optional

from ..LLMEnums import OpenAIEnums
from ._openai_compatible import OpenAICompatibleProvider


class OpenAIProvider(OpenAICompatibleProvider):
    provider_name = "OpenAI"

    def __init__(
        self,
        api_key: Optional[str],
        api_url: Optional[str] = None,
        default_input_max_characters: int = 4000,
        default_generation_max_output_tokens: int = 512,
        default_generation_temperature: float = 0.1,
        timeout_seconds: float = 60.0,
    ):
        super().__init__(
            api_key=api_key,
            api_url=api_url,
            default_input_max_characters=default_input_max_characters,
            default_generation_max_output_tokens=default_generation_max_output_tokens,
            default_generation_temperature=default_generation_temperature,
            timeout_seconds=timeout_seconds,
            enums=OpenAIEnums,
            logger=logging.getLogger(__name__),
        )
