import json
import logging

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse, StreamingResponse

from controllers import NLPController
from helpers.security import TenantContext, get_current_tenant, validate_identifier
from models import ResponseSignal
from models.ChunkModel import ChunkModel
from models.ConversationModel import ConversationModel
from models.ProjectModel import ProjectModel
from routes.schemes.nlp import AnswerRequest, PushRequest, SearchRequest

logger = logging.getLogger("uvicorn.error")

nlp_router = APIRouter(
    prefix="/api/v1/nlp",
    tags=["api_v1", "nlp"],
)


def _get_nlp_controller(request: Request) -> NLPController:
    return NLPController(
        vectordb_client=request.app.vectordb_client,
        generation_client=request.app.generation_client,
        embedding_client=request.app.embedding_client,
        template_parser=request.app.template_parser,
    )


def _serialize_source(doc) -> dict:
    return {
        "document_id": doc.document_id,
        "filename": doc.filename,
        "chunk_id": doc.chunk_id,
        "page_number": doc.page_number,
        "score": doc.score,
        "text": doc.text,
        "metadata": doc.metadata or {},
    }


@nlp_router.post("/index/push/{project_id}")
async def index_project(
    request: Request,
    project_id: str,
    push_request: PushRequest,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    chunk_model = await ChunkModel.create_instance(db_client=request.app.db_client)

    project = await project_model.get_project(project_id=safe_project_id, tenant_id=tenant.tenant_id)
    if not project:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.PROJECT_NOT_FOUND_ERROR.value},
        )

    nlp_controller = _get_nlp_controller(request)

    page_no = 1
    inserted_items_count = 0
    is_first_batch = True

    while True:
        page_chunks = await chunk_model.get_project_chunks(
            project_id=project.id,
            page_no=page_no,
            tenant_id=tenant.tenant_id,
        )
        if not page_chunks:
            if is_first_batch and push_request.do_reset == 1:
                nlp_controller.reset_vector_db_collection(project=project)
            break

        # Stable deterministic IDs from Mongo chunk ObjectId (or fallback sequential)
        chunks_ids = [str(chunk.id) for chunk in page_chunks]
        should_reset = (push_request.do_reset == 1) and is_first_batch

        is_inserted = nlp_controller.index_into_vector_db(
            project=project,
            chunks=page_chunks,
            do_reset=should_reset,
            chunks_ids=chunks_ids,
        )
        if not is_inserted:
            return JSONResponse(
                status_code=status.HTTP_502_BAD_GATEWAY,
                content={"signal": ResponseSignal.INSERT_INTO_VECTORDB_ERROR.value},
            )

        inserted_items_count += len(page_chunks)
        is_first_batch = False
        page_no += 1

    return JSONResponse(
        content={
            "signal": ResponseSignal.INSERT_INTO_VECTORDB_SUCCESS.value,
            "inserted_items_count": inserted_items_count,
        }
    )


@nlp_router.get("/index/info/{project_id}")
async def get_project_index_info(
    request: Request,
    project_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project(project_id=safe_project_id, tenant_id=tenant.tenant_id)
    if not project:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.PROJECT_NOT_FOUND_ERROR.value},
        )

    nlp_controller = _get_nlp_controller(request)
    collection_info = nlp_controller.get_vector_db_collection_info(project=project)

    return JSONResponse(
        content={
            "signal": ResponseSignal.VECTORDB_COLLECTION_RETRIEVED.value,
            "exists": collection_info is not None,
            "collection_info": collection_info,
        }
    )


@nlp_router.delete("/index/{project_id}")
async def delete_project_index(
    request: Request,
    project_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project(project_id=safe_project_id, tenant_id=tenant.tenant_id)
    if not project:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.PROJECT_NOT_FOUND_ERROR.value},
        )

    nlp_controller = _get_nlp_controller(request)
    deleted = nlp_controller.reset_vector_db_collection(project=project)
    return {
        "signal": ResponseSignal.VECTORDB_COLLECTION_DELETED.value,
        "deleted": bool(deleted),
    }


@nlp_router.post("/index/search/{project_id}")
async def search_index(
    request: Request,
    project_id: str,
    search_request: SearchRequest,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project(project_id=safe_project_id, tenant_id=tenant.tenant_id)
    if not project:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.PROJECT_NOT_FOUND_ERROR.value},
        )

    nlp_controller = _get_nlp_controller(request)
    results = nlp_controller.search_vector_db_collection(
        project=project,
        text=search_request.text,
        limit=search_request.limit,
        min_score=search_request.min_score,
        filters=search_request.filters,
    )

    if results is None:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={"signal": ResponseSignal.VECTORDB_SEARCH_ERROR.value},
        )

    return JSONResponse(
        content={
            "signal": ResponseSignal.VECTORDB_SEARCH_SUCCESS.value,
            "results": [_serialize_source(result) for result in results],
        }
    )


async def _load_prior_messages(request: Request, project, session_id: str, history_limit: int, tenant_id: str):
    if not session_id or history_limit <= 0:
        return []
    convo_model = await ConversationModel.create_instance(db_client=request.app.db_client)
    convo = await convo_model.get_conversation(
        project_id=project.id,
        session_id=session_id,
        tenant_id=tenant_id,
    )
    if not convo or not convo.messages:
        return []
    return convo.messages[-(history_limit * 2) :]


@nlp_router.post("/index/answer/{project_id}")
async def answer_rag(
    request: Request,
    project_id: str,
    answer_request: AnswerRequest,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project(project_id=safe_project_id, tenant_id=tenant.tenant_id)
    if not project:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.PROJECT_NOT_FOUND_ERROR.value},
        )

    settings = getattr(request.app, "settings", None)
    history_limit = (
        answer_request.history_limit
        if answer_request.history_limit is not None
        else (settings.DEFAULT_HISTORY_LIMIT if settings else 10)
    )

    prior_messages = []
    if answer_request.session_id:
        prior_messages = await _load_prior_messages(
            request=request,
            project=project,
            session_id=answer_request.session_id,
            history_limit=history_limit,
            tenant_id=tenant.tenant_id,
        )

    nlp_controller = _get_nlp_controller(request)
    answer, full_prompt, chat_history, retrieved_docs = nlp_controller.answer_rag_question(
        project=project,
        query=answer_request.text,
        limit=answer_request.limit,
        min_score=answer_request.min_score,
        filters=answer_request.filters,
        prior_messages=prior_messages,
    )

    if not answer:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY if retrieved_docs else status.HTTP_404_NOT_FOUND,
            content={
                "signal": ResponseSignal.RAG_ANSWER_ERROR.value,
                "message": "LLM generation failed" if retrieved_docs else "No relevant documents found in project index",
            },
        )

    if answer_request.session_id:
        convo_model = await ConversationModel.create_instance(db_client=request.app.db_client)
        await convo_model.append_turn(
            project_id=project.id,
            session_id=answer_request.session_id,
            user_message=answer_request.text,
            assistant_message=answer,
            tenant_id=tenant.tenant_id,
        )

    response_payload = {
        "signal": ResponseSignal.RAG_ANSWER_SUCCESS.value,
        "answer": answer,
        "session_id": answer_request.session_id,
        "full_prompt": full_prompt,
        "chat_history": chat_history,
    }
    if answer_request.include_sources:
        response_payload["sources"] = [_serialize_source(doc) for doc in retrieved_docs]

    return JSONResponse(content=response_payload)


@nlp_router.post("/index/answer/{project_id}/stream")
async def answer_rag_stream(
    request: Request,
    project_id: str,
    answer_request: AnswerRequest,
    tenant: TenantContext = Depends(get_current_tenant),
):
    safe_project_id = validate_identifier(project_id, "project_id")
    project_model = await ProjectModel.create_instance(db_client=request.app.db_client)
    project = await project_model.get_project(project_id=safe_project_id, tenant_id=tenant.tenant_id)
    if not project:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"signal": ResponseSignal.PROJECT_NOT_FOUND_ERROR.value},
        )

    settings = getattr(request.app, "settings", None)
    history_limit = (
        answer_request.history_limit
        if answer_request.history_limit is not None
        else (settings.DEFAULT_HISTORY_LIMIT if settings else 10)
    )

    prior_messages = []
    if answer_request.session_id:
        prior_messages = await _load_prior_messages(
            request=request,
            project=project,
            session_id=answer_request.session_id,
            history_limit=history_limit,
            tenant_id=tenant.tenant_id,
        )

    nlp_controller = _get_nlp_controller(request)
    token_iter, retrieved_docs = nlp_controller.answer_rag_question_stream(
        project=project,
        query=answer_request.text,
        limit=answer_request.limit,
        min_score=answer_request.min_score,
        filters=answer_request.filters,
        prior_messages=prior_messages,
    )

    if token_iter is None:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={
                "signal": ResponseSignal.RAG_ANSWER_ERROR.value,
                "message": "No relevant documents found in project index",
            },
        )

    async def event_generator():
        if answer_request.include_sources:
            sources_json = json.dumps([_serialize_source(doc) for doc in retrieved_docs])
            yield f"event: sources\ndata: {sources_json}\n\n"

        chunks = []
        for token in token_iter:
            chunks.append(token)
            yield f"event: token\ndata: {json.dumps({'token': token})}\n\n"

        full_answer = "".join(chunks)
        if answer_request.session_id and full_answer:
            convo_model = await ConversationModel.create_instance(db_client=request.app.db_client)
            await convo_model.append_turn(
                project_id=project.id,
                session_id=answer_request.session_id,
                user_message=answer_request.text,
                assistant_message=full_answer,
                tenant_id=tenant.tenant_id,
            )

        yield f"event: done\ndata: {json.dumps({'signal': ResponseSignal.RAG_ANSWER_SUCCESS.value, 'session_id': answer_request.session_id})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
