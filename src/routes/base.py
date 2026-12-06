from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse

from helpers.config import Settings, get_settings

base_router = APIRouter(
    prefix="/api/v1",
    tags=["api_v1", "system"],
)


@base_router.get("/")
async def welcome(app_settings: Settings = Depends(get_settings)):
    return {
        "app_name": app_settings.APP_NAME,
        "app_version": app_settings.APP_VERSION,
    }


@base_router.get("/health")
async def health_check(app_settings: Settings = Depends(get_settings)):
    return {
        "status": "ok",
        "app_name": app_settings.APP_NAME,
        "app_version": app_settings.APP_VERSION,
    }


@base_router.get("/ready")
async def readiness_check(request: Request, app_settings: Settings = Depends(get_settings)):
    settings = getattr(request.app, "settings", None) or app_settings

    mongo_ok = False
    mongo_conn = getattr(request.app, "mongo_conn", None)
    if mongo_conn is not None:
        try:
            await mongo_conn.admin.command("ping")
            mongo_ok = True
        except Exception:
            mongo_ok = False

    vectordb_ok = False
    vectordb_client = getattr(request.app, "vectordb_client", None)
    if vectordb_client is not None:
        try:
            vectordb_ok = bool(vectordb_client.health_check())
        except Exception:
            vectordb_ok = False

    generation_client = getattr(request.app, "generation_client", None)
    embedding_client = getattr(request.app, "embedding_client", None)

    ready = mongo_ok and vectordb_ok
    payload = {
        "status": "ready" if ready else "degraded",
        "app_name": settings.APP_NAME,
        "app_version": settings.APP_VERSION,
        "dependencies": {
            "mongodb": "up" if mongo_ok else "down",
            "vectordb": {
                "backend": settings.VECTOR_DB_BACKEND,
                "status": "up" if vectordb_ok else "down",
            },
            "generation_provider": {
                "backend": settings.GENERATION_BACKEND,
                "configured": bool(generation_client and getattr(generation_client, "client", None)),
            },
            "embedding_provider": {
                "backend": settings.EMBEDDING_BACKEND,
                "configured": bool(embedding_client and getattr(embedding_client, "client", None)),
            },
        },
    }

    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
    )
