import logging
from typing import Optional

from ..LLMEnums import OpenRouterEnums
from ._openai_compatible import OpenAICompatibleProvider


class OpenRouterProvider(OpenAICompatibleProvider):
    provider_name = "OpenRouter"

    def __init__(
        self,
        api_key: Optional[str],
        api_url: Optional[str] = None,
        default_input_max_characters: int = 4000,
        default_generation_max_output_tokens: int = 512,
        default_generation_temperature: float = 0.1,
        timeout_seconds: float = 60.0,
    ):
        resolved_url = api_url if api_url and len(api_url) else "https://openrouter.ai/api/v1"
        super().__init__(
            api_key=api_key,
            api_url=resolved_url,
            default_input_max_characters=default_input_max_characters,
            default_generation_max_output_tokens=default_generation_max_output_tokens,
            default_generation_temperature=default_generation_temperature,
            timeout_seconds=timeout_seconds,
            enums=OpenRouterEnums,
            logger=logging.getLogger(__name__),
        )
