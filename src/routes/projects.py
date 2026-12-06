from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import JSONResponse

from controllers import NLPController, ProjectController
from helpers.security import TenantContext, get_current_tenant, validate_identifier
from models import ResponseSignal
from models.AssetModel import AssetModel
from models.ChunkModel import ChunkModel
from models.ConversationModel import ConversationModel
from models.ProjectModel import ProjectModel

from .schemes.projects import CreateProjectRequest, UpdateProjectRequest

projects_router = APIRouter(
    prefix="/api/v1/projects",
    tags=["api_v1", "projects"],
)


def _serialize_project(project) -> dict:
    return {
        "id": str(project.id),
        "project_id": project.project_id,
        "tenant_id": project.tenant_id,
        "name": project.name,
        "description": project.description,
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "updated_at": project.updated_at.isoformat() if project.updated_at else None,
    }


@projects_router.post("", status_code=status.HTTP_201_CREATED)
async def create_project(
    request: Request,
    payload: CreateProjectRequest,
    tenant: TenantContext = Depends(get_current_tenant),
):
    project_id = validate_identifier(payload.project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)

    existing = await project_model.get_project(project_id=project_id, tenant_id=tenant.tenant_id)
    if existing is not None:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"signal": ResponseSignal.PROJECT_ALREADY_EXISTS_ERROR.value},
        )

    project = await project_model.get_project_or_create_one(
        project_id=project_id,
        tenant_id=tenant.tenant_id,
        name=payload.name,
        description=payload.description,
    )
    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content={
            "signal": ResponseSignal.PROJECT_CREATED_SUCCESS.value,
            "project": _serialize_project(project),
        },
    )


@projects_router.get("")
async def list_projects(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    tenant: TenantContext = Depends(get_current_tenant),
):
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    projects, total_pages = await project_model.get_all_projects(
        tenant_id=tenant.tenant_id,
        page=page,
        page_size=page_size,
    )
    return {
        "projects": [_serialize_project(p) for p in projects],
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@projects_router.get("/{project_id}")
async def get_project(
    request: Request,
    project_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project(project_id=safe_project_id, tenant_id=tenant.tenant_id)
    if project is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.PROJECT_NOT_FOUND_ERROR.value},
        )

    asset_model = await AssetModel.create_instance(db_client=request.app.db_client)
    chunk_model = await ChunkModel.create_instance(db_client=request.app.db_client)
    assets = await asset_model.get_all_project_assets(
        asset_project_id=project.id,
        tenant_id=tenant.tenant_id,
    )
    chunk_count = await chunk_model.count_project_chunks(
        project_id=project.id,
        tenant_id=tenant.tenant_id,
    )

    return {
        "project": _serialize_project(project),
        "stats": {
            "documents_count": len(assets),
            "chunks_count": chunk_count,
        },
    }


@projects_router.patch("/{project_id}")
async def update_project(
    request: Request,
    project_id: str,
    payload: UpdateProjectRequest,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    updated = await project_model.update_project(
        project_id=safe_project_id,
        tenant_id=tenant.tenant_id,
        name=payload.name,
        description=payload.description,
    )
    if updated is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.PROJECT_NOT_FOUND_ERROR.value},
        )
    return {
        "signal": ResponseSignal.PROJECT_UPDATED_SUCCESS.value,
        "project": _serialize_project(updated),
    }


@projects_router.delete("/{project_id}")
async def delete_project(
    request: Request,
    project_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project(project_id=safe_project_id, tenant_id=tenant.tenant_id)
    if project is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.PROJECT_NOT_FOUND_ERROR.value},
        )

    # Delete vectors in VectorDB
    if getattr(request.app, "vectordb_client", None):
        nlp_controller = NLPController(
            vectordb_client=request.app.vectordb_client,
            generation_client=request.app.generation_client,
            embedding_client=request.app.embedding_client,
            template_parser=request.app.template_parser,
        )
        nlp_controller.reset_vector_db_collection(project=project)

    # Delete MongoDB chunks, assets, conversations, and project record
    chunk_model = await ChunkModel.create_instance(db_client=request.app.db_client)
    asset_model = await AssetModel.create_instance(db_client=request.app.db_client)
    convo_model = await ConversationModel.create_instance(db_client=request.app.db_client)

    await chunk_model.delete_chunks_by_project_id(project_id=project.id, tenant_id=tenant.tenant_id)
    await asset_model.delete_assets_by_project_id(asset_project_id=project.id, tenant_id=tenant.tenant_id)
    await convo_model.delete_project_conversations(project_id=project.id, tenant_id=tenant.tenant_id)
    await project_model.delete_project(project_id=safe_project_id, tenant_id=tenant.tenant_id)

    # Delete stored files on disk
    ProjectController().delete_project_files(project_id=safe_project_id, tenant_id=tenant.tenant_id)

    return {"signal": ResponseSignal.PROJECT_DELETED_SUCCESS.value}
