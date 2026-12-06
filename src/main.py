import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from motor.motor_asyncio import AsyncIOMotorClient

from helpers.config import get_settings
from helpers.rate_limit import InMemoryRateLimitMiddleware
from models.AssetModel import AssetModel
from models.ChunkModel import ChunkModel
from models.ConversationModel import ConversationModel
from models.ProjectModel import ProjectModel
from routes import base, data, nlp, projects
from stores.llms.LLMProviderFactory import LLMProviderFactory
from stores.llms.templates.template_parser import TemplateParser
from stores.vectordb.VectorDBProviderFactory import VectorDBProviderFactory

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = getattr(app, "settings", None) or get_settings()
    app.settings = settings

    # Allow dependency injection / overrides in tests
    if not getattr(app, "mongo_conn", None):
        app.mongo_conn = AsyncIOMotorClient(settings.mongo_connection_url)
    if not getattr(app, "db_client", None):
        app.db_client = app.mongo_conn[settings.mongo_database_name]

    # Ensure MongoDB indexes once at startup (best-effort)
    try:
        for model_cls in (ProjectModel, AssetModel, ChunkModel, ConversationModel):
            await model_cls.create_instance(app.db_client)
    except Exception as exc:
        logger.warning(f"MongoDB index initialization deferred: {type(exc).__name__}")

    llm_provider_factory = LLMProviderFactory(settings)

    if not getattr(app, "generation_client", None):
        app.generation_client = llm_provider_factory.create(provider=settings.GENERATION_BACKEND)
        if app.generation_client and settings.GENERATION_MODEL_ID:
            app.generation_client.set_generation_model(model_id=settings.GENERATION_MODEL_ID)

    if not getattr(app, "embedding_client", None):
        app.embedding_client = llm_provider_factory.create(provider=settings.EMBEDDING_BACKEND)
        if app.embedding_client and settings.EMBEDDING_MODEL_ID:
            app.embedding_client.set_embedding_model(
                model_id=settings.EMBEDDING_MODEL_ID,
                embedding_size=settings.EMBEDDING_MODEL_SIZE,
            )

    if not getattr(app, "vectordb_client", None):
        vectordb_provider_factory = VectorDBProviderFactory(settings)
        app.vectordb_client = vectordb_provider_factory.create(provider=settings.VECTOR_DB_BACKEND)
        if app.vectordb_client:
            app.vectordb_client.connect()

    if not getattr(app, "template_parser", None):
        app.template_parser = TemplateParser(
            language=settings.PRIMARY_LANG,
            default_language=settings.DEFAULT_LANG,
        )

    yield

    if getattr(app, "vectordb_client", None):
        app.vectordb_client.disconnect()
    if getattr(app, "mongo_conn", None):
        app.mongo_conn.close()


def create_app(custom_settings=None) -> FastAPI:
    settings = custom_settings or get_settings()
    application = FastAPI(
        title="RAG Platform API",
        description="Language-agnostic open-source RAG infrastructure over HTTP.",
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )
    application.settings = settings

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(
        InMemoryRateLimitMiddleware,
        max_requests=settings.RATE_LIMIT_REQUESTS,
        window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
        enabled=settings.RATE_LIMIT_ENABLED,
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled error on {request.method} {request.url.path}: {type(exc).__name__}")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "signal": "internal_server_error",
                "message": "An unexpected internal error occurred.",
            },
        )

    application.include_router(base.base_router)
    application.include_router(projects.projects_router)
    application.include_router(data.data_router)
    application.include_router(nlp.nlp_router)

    return application


app = create_app()
