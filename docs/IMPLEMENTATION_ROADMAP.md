# Implementation Roadmap: Language-Agnostic Open-Source RAG Platform

## 1. Current Architecture (As Inspected)

The repository (`H:\A-Windows\Ai-Projects\Rag`) is a Python/FastAPI RAG backend organized in an MVC-style structure under `src/`:

- **Entrypoint**: `src/main.py` initializes MongoDB (`AsyncIOMotorClient`), generation/embedding LLM clients (`LLMProviderFactory`), vector DB (`VectorDBProviderFactory`), and `TemplateParser`, registering `base`, `data`, and `nlp` routers.
- **Routes**:
  - `src/routes/base.py`: `GET /api/v1/`
  - `src/routes/data.py`: `POST /api/v1/data/upload/{project_id}`, `POST /api/v1/data/process/{project_id}`
  - `src/routes/nlp.py` (uncommitted): `POST /api/v1/nlp/index/push/{project_id}`, `GET /api/v1/nlp/index/info/{project_id}`, `POST /api/v1/nlp/index/search/{project_id}`, `POST /api/v1/nlp/index/answer/{project_id}`
- **Controllers**: `BaseController`, `ProjectController`, `DataController`, `ProcessController`, `NLPController`.
- **Models & Schemas**: MongoDB collections (`projects`, `assets`, `chunks`) accessed via `ProjectModel`, `AssetModel`, `ChunkModel`.
- **Providers (`src/stores/`)**:
  - LLMs: `OpenAIProvider`, `CoHereProvider`, `OpenRouterProvider` (uncommitted).
  - Vector DB: `QdrantDBProvider` (embedded local SQLite path only); `PGVectorProvider` is referenced in `VectorDBProviderFactory` and `.env.example` but missing.
- **Deployment**: `docker/docker-compose.yml` only defines a `mongodb` service; no `Dockerfile` or `qdrant` service exists.

---

## 2. Identified Technical Debt & Critical Issues

1. **Exposed Secret**: An OpenRouter API key is hardcoded in `src/.env`, `src/.env.example`, and `src/helpers/config.py`. `src/.env` is currently tracked in Git (though the OpenRouter key is not yet in committed Git history).
2. **Undefined `ResponseSignal` Enum Members**: `data.py` and `nlp.py` reference 10 enum values missing from `src/models/enums/ResponseEnums.py`, causing `AttributeError` at runtime.
3. **Embedding Vector Shape Mismatch**: `OpenAIProvider`, `OpenRouterProvider`, and `CoHereProvider` return `List[List[float]]` for single strings, while `NLPController` wraps them in a list comprehension (`List[List[List[float]]]`) and passes 2D/3D nested lists to Qdrant.
4. **Cohere Provider Enum Bugs**: Compares string `document_type` against `DocumentTypeEnum.QUERY` (Enum object) and passes Enum objects instead of `.value` strings to the Cohere SDK.
5. **Qdrant `do_reset` Pagination Bug**: `routes/nlp.py` passes `do_reset` inside the pagination loop, deleting earlier pages on multi-page indexing runs.
6. **Upload/Process `file_id` Mismatch**: `/data/upload` returns MongoDB `ObjectId`, whereas `/data/process` queries `asset_name` (disk filename).
7. **MongoDB / Qdrant Consistency**: Resetting/reprocessing chunks does not synchronize Qdrant vectors; deleting individual files or indexes is unsupported.
8. **LLM Provider Safety**: Mutable default `chat_history=[]`, in-place mutation, missing `process_text` truncation in OpenAI/OpenRouter, no timeouts or exception handling.
9. **Misleading `PGVector` Default**: `.env.example` defaults `VECTOR_DB_BACKEND="PGVECTOR"`, which raises `NotImplementedError` on startup.
10. **No Auth, Multi-Tenancy, Tests, CI, or App Containerization**.

---

## 3. Target Architecture

We will evolve the existing `src/` layout conservatively (preserving existing import paths and working endpoints where possible while introducing clean core abstractions, security, and new modules):

```text
Rag/
├── src/
│   ├── main.py                      # FastAPI app, lifespan, middleware, error handlers
│   ├── helpers/                     # Settings, security/auth, rate limiting, logging
│   ├── core/                        # Shared exceptions, entities, retrieval/chunking contracts
│   ├── routes/                      # Versioned REST API (/api/v1): system, projects, data, nlp
│   ├── controllers/                 # Application orchestration (project, data, process, nlp, conversation)
│   ├── models/                      # MongoDB repositories + Pydantic schemas + enums
│   └── stores/
│       ├── llms/                    # LLM & Embedding providers + prompt templates
│       ├── vectordb/                # VectorDB providers (Qdrant HTTP/local; PGVector documented planned)
│       └── loaders/                 # Modular document loaders (PDF, TXT, MD, DOCX, HTML, CSV)
├── tests/                           # Unit, provider adapter, API contract, & integration tests
├── docs/                            # Roadmap, API reference, integration & deployment guides
├── examples/                        # C# (.NET), Node.js, and Python REST integration examples
├── .github/                         # CI workflow + issue/PR templates
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── .gitignore
```

---

## 4. Planned Modules & Contracts

### 4.1 Security & Multi-Tenancy Model
- **Authentication**: API key authentication via `X-API-Key` or `Authorization: Bearer <token>`, configured via `AUTH_ENABLED` and `API_KEYS` (supporting `key:tenant_id` pairs or comma-separated keys).
- **Tenant Isolation**: Every `Project`, `Asset`, `DataChunk`, and `Conversation` stores `tenant_id`. Every route scopes queries and vector collection names (`collection_{tenant_id}_{project_id}` or sanitized equivalent) to the authenticated tenant.
- **Upload Safety**: Validate both extension and MIME type, enforce `FILE_MAX_SIZE` using streamed byte counting (even when `file.size` is `None`), sanitize filenames, and validate `project_id` against path traversal.
- **Rate Limiting & CORS**: Configurable `CORS_ORIGINS` and in-memory sliding-window rate limiter middleware.
- **Known Scope Limitation**: Static env-configured API keys and in-memory rate limiting are designed for single-instance or self-hosted deployments; multi-replica deployments should use Redis rate limiting and a persistent key store in a future milestone.

### 4.2 API Contract (`/api/v1`)
- **System**: `GET /api/v1/`, `GET /api/v1/health`, `GET /api/v1/ready`
- **Projects**: `POST /api/v1/projects`, `GET /api/v1/projects`, `GET /api/v1/projects/{project_id}`, `PATCH /api/v1/projects/{project_id}`, `DELETE /api/v1/projects/{project_id}`
- **Documents (`data`)**:
  - `POST /api/v1/data/upload/{project_id}`
  - `GET /api/v1/data/files/{project_id}`
  - `GET /api/v1/data/files/{project_id}/{file_id}`
  - `DELETE /api/v1/data/files/{project_id}/{file_id}`
  - `POST /api/v1/data/process/{project_id}` (supports `file_id` by ObjectId or `asset_name`, `chunking_strategy`, `chunk_size`, `overlap_size`, `do_reset`)
- **Indexing, Retrieval & RAG (`nlp`)**:
  - `POST /api/v1/nlp/index/push/{project_id}`
  - `GET /api/v1/nlp/index/info/{project_id}`
  - `DELETE /api/v1/nlp/index/{project_id}`
  - `POST /api/v1/nlp/index/search/{project_id}` (`text`, `limit`, `min_score`, `filters`)
  - `POST /api/v1/nlp/index/answer/{project_id}` (`text`, `limit`, `min_score`, `filters`, `session_id`, `history_limit`, `include_sources`) -> returns `answer`, `sources`, `session_id`, `full_prompt`, `chat_history`
  - `POST /api/v1/nlp/index/answer/{project_id}/stream` (SSE streaming)

### 4.3 Provider & Processing Improvements
- **Embeddings**: Separate `embed_text(text, document_type)` (1D `List[float]`) and `embed_batch(texts, document_type)` (`List[List[float]]`), with dimension validation against `EMBEDDING_MODEL_SIZE` and provider error handling.
- **Qdrant**: Support `VECTOR_DB_URL` (e.g., `http://qdrant:6333` in Docker) as well as local `VECTOR_DB_PATH` fallback, payload-based chunk/asset deletion, metadata filtering, and `min_score` thresholding.
- **PGVector**: Removed from default `.env.example` and documented as planned support until implemented and tested.
- **Document Loaders & Chunking**: Support `.txt`, `.pdf`, `.md`, `.docx`, `.html`, `.csv`; support `recursive`, `character`, and `token` chunking strategies.

### 4.4 Docker Architecture
- Root `Dockerfile` (Python 3.11-slim, non-root user, healthcheck)
- Root `docker-compose.yml`:
  - `mongodb` (`mongo:7-jammy`, persistent volume `mongodb_data`, internal network, healthcheck, no public port exposed by default)
  - `qdrant` (`qdrant/qdrant:v1.11.3`, persistent volume `qdrant_data`, internal network, healthcheck, no public port exposed by default)
  - `api` (built from `Dockerfile`, connects to `mongodb:27017` and `http://qdrant:6333`, persistent `rag_uploads` volume, port `8000`, healthcheck)

### 4.5 Testing & Future SDK Strategy
- **Testing**: `pytest` + `httpx` AsyncClient/TestClient using mocked LLM/embedding clients, in-memory/fake MongoDB test doubles, and isolated temp Qdrant storage.
- **CI**: GitHub Actions workflow running `ruff` + `pytest`.
- **Future SDK Strategy**: Keep REST + OpenAPI schema (`/openapi.json`) as the single source of truth. Build thin typed wrappers (`.NET`, `TypeScript/Node`, `Python`, `Java`) in subsequent milestones without duplicating RAG logic.

---

## 5. Milestones & Acceptance Criteria

- **Milestone 1 (Current Target)**:
  - Secrets removed from code/templates; `.env` ignored at root; owner notified to rotate exposed key.
  - All critical runtime bugs resolved.
  - Versioned `/api/v1` contract with project/document/index CRUD, citations, conversation memory, and SSE streaming.
  - Real API key auth & tenant isolation enforced across endpoints.
  - Reproducible `docker compose up -d` verified end-to-end.
  - Automated `pytest` suite passing, CI workflow added, and C# / Node.js / Python integration examples documented.
- **Milestone 2 (Planned)**:
  - `PGVectorProvider` implementation & tests; hybrid retrieval (BM25 + dense) and reranker adapters (e.g., Cohere Rerank); Redis-backed rate limiting.
- **Milestone 3 (Planned)**:
  - Official client SDK packages (`.NET`, `TypeScript`, `Python`) generated/tested against OpenAPI contract.
