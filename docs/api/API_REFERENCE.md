# API Reference (`/api/v1`)

All endpoints except `/api/v1/`, `/api/v1/health`, and `/api/v1/ready` require an API key header when `AUTH_ENABLED=true`:
- `X-API-Key: <your-api-key>` or `Authorization: Bearer <your-api-key>`

## System Endpoints
- `GET /api/v1/` — Returns `app_name` and `app_version`.
- `GET /api/v1/health` — Liveness probe (`200 OK`).
- `GET /api/v1/ready` — Checks MongoDB `ping`, VectorDB connectivity, and provider configuration (`200 OK` or `503 Service Unavailable`).

## Projects
- `POST /api/v1/projects` — Create a project (`{"project_id": "kb-1", "name": "Docs", "description": "..."}`).
- `GET /api/v1/projects?page=1&page_size=20` — List tenant projects.
- `GET /api/v1/projects/{project_id}` — Get project metadata and document/chunk counts.
- `PATCH /api/v1/projects/{project_id}` — Update `name` / `description`.
- `DELETE /api/v1/projects/{project_id}` — Delete project, files, MongoDB records, conversations, and Qdrant collection.

## Documents (`/api/v1/data`)
- `POST /api/v1/data/upload/{project_id}` — Multipart upload (`file`). Returns `file_id`, `asset_name`, `filename`, `asset_size`.
- `GET /api/v1/data/files/{project_id}` — List documents in a project.
- `GET /api/v1/data/files/{project_id}/{file_id}` — Get document metadata (accepts `file_id` or `asset_name`).
- `DELETE /api/v1/data/files/{project_id}/{file_id}` — Delete file from disk, MongoDB, and Qdrant vectors.
- `POST /api/v1/data/process/{project_id}` — Chunk one document (`file_id`) or all project documents (`file_id: null`).
  ```json
  {
    "file_id": null,
    "chunk_size": 500,
    "overlap_size": 50,
    "chunking_strategy": "recursive",
    "do_reset": 0
  }
  ```

## Indexing, Search & RAG (`/api/v1/nlp`)
- `POST /api/v1/nlp/index/push/{project_id}` — Embed and index chunks into Qdrant (`{"do_reset": 1}`).
- `GET /api/v1/nlp/index/info/{project_id}` — Retrieve vector collection metadata.
- `DELETE /api/v1/nlp/index/{project_id}` — Delete vector collection for the project.
- `POST /api/v1/nlp/index/search/{project_id}` — Semantic search with optional `min_score` and metadata `filters`.
  ```json
  {
    "text": "deployment architecture",
    "limit": 5,
    "min_score": 0.25,
    "filters": {"document_id": "66f1..."}
  }
  ```
- `POST /api/v1/nlp/index/answer/{project_id}` — Grounded RAG answer with optional `session_id`, `history_limit`, and `include_sources`.
- `POST /api/v1/nlp/index/answer/{project_id}/stream` — Server-Sent Events (`event: sources`, `event: token`, `event: done`).
