import logging
import os

from fastapi import APIRouter, Depends, Request, UploadFile, status
from fastapi.responses import JSONResponse

from controllers import DataController, NLPController, ProcessController, ProjectController
from helpers.security import TenantContext, get_current_tenant, validate_identifier
from models import ResponseSignal
from models.AssetModel import AssetModel
from models.ChunkModel import ChunkModel
from models.db_schemes import Asset, DataChunk
from models.enums.AssetTypeEnum import AssetTypeEnum
from models.ProjectModel import ProjectModel

from .schemes.data import ProcessRequest

logger = logging.getLogger("uvicorn.error")

data_router = APIRouter(
    prefix="/api/v1/data",
    tags=["api_v1", "data"],
)


def _serialize_asset(asset: Asset) -> dict:
    return {
        "file_id": str(asset.id),
        "asset_name": asset.asset_name,
        "filename": asset.original_filename or asset.asset_name,
        "content_type": asset.content_type,
        "asset_type": asset.asset_type,
        "asset_size": asset.asset_size,
        "uploaded_at": asset.asset_pushed_at.isoformat() if asset.asset_pushed_at else None,
    }


@data_router.post("/upload/{project_id}")
async def upload_data(
    request: Request,
    project_id: str,
    file: UploadFile,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project_or_create_one(
        project_id=safe_project_id,
        tenant_id=tenant.tenant_id,
    )

    data_controller = DataController(app_settings=getattr(request.app, "settings", None))
    is_valid, result_signal = data_controller.validate_uploaded_file(file=file)
    if not is_valid:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"signal": result_signal},
        )

    file_path, file_id = data_controller.generate_unique_filepath(
        orig_file_name=file.filename or "document.txt",
        project_id=safe_project_id,
        tenant_id=tenant.tenant_id,
    )

    saved, total_bytes, save_signal = await data_controller.save_uploaded_file(
        file=file,
        file_path=file_path,
    )
    if not saved:
        err_status = (
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
            if save_signal == ResponseSignal.FILE_SIZE_EXCEEDED.value
            else status.HTTP_400_BAD_REQUEST
        )
        return JSONResponse(status_code=err_status, content={"signal": save_signal})

    asset_model = await AssetModel.create_instance(db_client=request.app.db_client)
    asset_resource = Asset(
        tenant_id=tenant.tenant_id,
        asset_project_id=project.id,
        asset_type=AssetTypeEnum.FILE.value,
        asset_name=file_id,
        original_filename=file.filename or file_id,
        content_type=file.content_type,
        asset_size=total_bytes,
    )
    asset_record = await asset_model.create_asset(asset=asset_resource)

    return JSONResponse(
        content={
            "signal": ResponseSignal.FILE_UPLOAD_SUCCESS.value,
            "file_id": str(asset_record.id),
            "asset_name": asset_record.asset_name,
            "filename": asset_record.original_filename,
            "asset_size": asset_record.asset_size,
        }
    )


@data_router.get("/files/{project_id}")
async def list_project_files(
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
    assets = await asset_model.get_all_project_assets(
        asset_project_id=project.id,
        asset_type=AssetTypeEnum.FILE.value,
        tenant_id=tenant.tenant_id,
    )
    return {"files": [_serialize_asset(a) for a in assets]}


@data_router.get("/files/{project_id}/{file_id}")
async def get_project_file(
    request: Request,
    project_id: str,
    file_id: str,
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
    asset = await asset_model.get_asset_record(
        asset_project_id=project.id,
        asset_identifier=file_id,
        tenant_id=tenant.tenant_id,
    )
    if asset is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.FILE_ID_ERROR.value},
        )
    return {"file": _serialize_asset(asset)}


@data_router.delete("/files/{project_id}/{file_id}")
async def delete_project_file(
    request: Request,
    project_id: str,
    file_id: str,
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
    asset = await asset_model.get_asset_record(
        asset_project_id=project.id,
        asset_identifier=file_id,
        tenant_id=tenant.tenant_id,
    )
    if asset is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.FILE_ID_ERROR.value},
        )

    # Remove vectors for this document
    if getattr(request.app, "vectordb_client", None):
        nlp_controller = NLPController(
            vectordb_client=request.app.vectordb_client,
            generation_client=request.app.generation_client,
            embedding_client=request.app.embedding_client,
            template_parser=request.app.template_parser,
        )
        nlp_controller.delete_document_vectors(project=project, document_id=str(asset.id))

    # Remove chunks and asset metadata
    chunk_model = await ChunkModel.create_instance(db_client=request.app.db_client)
    deleted_chunks = await chunk_model.delete_chunks_by_asset_id(
        asset_id=asset.id,
        project_id=project.id,
        tenant_id=tenant.tenant_id,
    )
    await asset_model.delete_asset(
        asset_id=asset.id,
        asset_project_id=project.id,
        tenant_id=tenant.tenant_id,
    )

    # Remove file from disk
    project_dir = ProjectController().get_project_path(
        project_id=safe_project_id,
        tenant_id=tenant.tenant_id,
        create=False,
    )
    file_path = os.path.join(project_dir, os.path.basename(asset.asset_name))
    if os.path.exists(file_path):
        os.remove(file_path)

    return {
        "signal": ResponseSignal.FILE_DELETED_SUCCESS.value,
        "deleted_chunks": deleted_chunks,
    }


@data_router.post("/process/{project_id}")
async def process_endpoint(
    request: Request,
    project_id: str,
    process_request: ProcessRequest,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    chunk_size = process_request.chunk_size
    overlap_size = process_request.overlap_size
    chunking_strategy = process_request.chunking_strategy
    do_reset = process_request.do_reset

    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project_or_create_one(
        project_id=safe_project_id,
        tenant_id=tenant.tenant_id,
    )

    asset_model = await AssetModel.create_instance(db_client=request.app.db_client)
    assets_to_process = []

    if process_request.file_id:
        asset_record = await asset_model.get_asset_record(
            asset_project_id=project.id,
            asset_identifier=process_request.file_id,
            tenant_id=tenant.tenant_id,
        )
        if asset_record is None:
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={"signal": ResponseSignal.FILE_ID_ERROR.value},
            )
        assets_to_process = [asset_record]
    else:
        assets_to_process = await asset_model.get_all_project_assets(
            asset_project_id=project.id,
            asset_type=AssetTypeEnum.FILE.value,
            tenant_id=tenant.tenant_id,
        )

    if not assets_to_process:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"signal": ResponseSignal.NO_FILES_ERROR.value},
        )

    process_controller = ProcessController(project_id=safe_project_id, tenant_id=tenant.tenant_id)
    chunk_model = await ChunkModel.create_instance(db_client=request.app.db_client)
    nlp_controller = (
        NLPController(
            vectordb_client=request.app.vectordb_client,
            generation_client=request.app.generation_client,
            embedding_client=request.app.embedding_client,
            template_parser=request.app.template_parser,
        )
        if getattr(request.app, "vectordb_client", None)
        else None
    )

    # Full project reset only when processing the whole project with do_reset=1
    if do_reset == 1 and not process_request.file_id:
        await chunk_model.delete_chunks_by_project_id(project_id=project.id, tenant_id=tenant.tenant_id)
        if nlp_controller:
            nlp_controller.reset_vector_db_collection(project=project)

    no_records = 0
    no_files = 0

    for asset in assets_to_process:
        base_metadata = {
            "document_id": str(asset.id),
            "filename": asset.original_filename or asset.asset_name,
            "asset_name": asset.asset_name,
        }
        file_content = process_controller.get_file_content(
            file_id=asset.asset_name,
            base_metadata=base_metadata,
        )
        if not file_content:
            logger.error(f"Error loading file content for asset: {asset.asset_name}")
            continue

        file_chunks = process_controller.process_file_content(
            file_content=file_content,
            file_id=asset.asset_name,
            chunk_size=chunk_size,
            overlap_size=overlap_size,
            chunking_strategy=chunking_strategy,
        )
        if not file_chunks:
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={"signal": ResponseSignal.PROCESSING_FAILED.value},
            )

        # Prevent duplicate chunks & stale vectors for this specific asset on reprocess
        await chunk_model.delete_chunks_by_asset_id(
            asset_id=asset.id,
            project_id=project.id,
            tenant_id=tenant.tenant_id,
        )
        if nlp_controller and not (do_reset == 1 and not process_request.file_id):
            nlp_controller.delete_document_vectors(project=project, document_id=str(asset.id))

        file_chunks_records = [
            DataChunk(
                tenant_id=tenant.tenant_id,
                chunk_text=chunk.page_content,
                chunk_metadata=chunk.metadata,
                chunk_order=i + 1,
                chunk_project_id=project.id,
                chunk_asset_id=asset.id,
            )
            for i, chunk in enumerate(file_chunks)
        ]

        no_records += await chunk_model.insert_many_chunks(chunks=file_chunks_records)
        no_files += 1

    if no_files == 0:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"signal": ResponseSignal.PROCESSING_FAILED.value},
        )

    return JSONResponse(
        content={
            "signal": ResponseSignal.PROCESSING_SUCCESS.value,
            "inserted_chunks": no_records,
            "processed_files": no_files,
        }
    )
