from fastapi import FastAPI
from dotenv import load_dotenv
from helpers.config import get_settings
from stores.llms import LLMProviderFactory


load_dotenv('.env')
from routes import data
from routes import base


settings = get_settings()
llm_provider_factory = LLMProviderFactory(settings)




app = FastAPI()


# generation client
app.generation_client = llm_provider_factory.create(provider=settings.GENERATION_BACKEND)
app.generation_client.set_generation_model(model_id = settings.GENERATION_MODEL_ID)


app.include_router(base.base_router)
app.include_router(data.data_router)
