from .LLMEnums import LLMEnums
from .providers import CoHereProvider, OpenAIProvider, OpenRouterProvider


class LLMProviderFactory:
    def __init__(self, config):
        self.config = config

    def create(self, provider: str):
        provider_name = (provider or "").strip().upper()

        if provider_name == LLMEnums.OPENAI.value:
            return OpenAIProvider(
                api_key=self.config.OPENAI_API_KEY,
                api_url=self.config.OPENAI_API_URL,
                default_input_max_characters=self.config.input_max_characters,
                default_generation_max_output_tokens=self.config.generation_max_tokens,
                default_generation_temperature=self.config.generation_temperature,
                timeout_seconds=self.config.LLM_TIMEOUT_SECONDS,
            )

        if provider_name == LLMEnums.COHERE.value:
            return CoHereProvider(
                api_key=self.config.COHERE_API_KEY,
                default_input_max_characters=self.config.input_max_characters,
                default_generation_max_output_tokens=self.config.generation_max_tokens,
                default_generation_temperature=self.config.generation_temperature,
                timeout_seconds=self.config.LLM_TIMEOUT_SECONDS,
            )

        if provider_name == LLMEnums.OPENROUTER.value:
            return OpenRouterProvider(
                api_key=self.config.OPENROUTER_API_KEY,
                api_url=self.config.OPENROUTER_API_URL,
                default_input_max_characters=self.config.input_max_characters,
                default_generation_max_output_tokens=self.config.generation_max_tokens,
                default_generation_temperature=self.config.generation_temperature,
                timeout_seconds=self.config.LLM_TIMEOUT_SECONDS,
            )

        return None
