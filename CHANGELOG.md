# Changelog

## [Unreleased] — Platform Foundation Milestone
### Security
- Removed hardcoded OpenRouter API key defaults from `src/helpers/config.py`, `src/.env.example`, and `src/.env`, untracked `src/.env`, and added a root `.gitignore`.
- Added API key authentication (`X-API-Key` / `Authorization: Bearer`) with `tenant_id` isolation across projects, files, chunks, vectors, and conversations.
- Added streaming upload size enforcement, path-traversal identifier validation, CORS, and sliding-window rate limiting.

### Fixed
- Added missing `ResponseSignal` enum members in `src/models/enums/ResponseEnums.py`.
- Fixed embedding vector shape contract (`embed_text` returns 1D `List[float]`, `embed_batch` returns `List[List[float]]`) and updated `NLPController` batch indexing.
- Fixed `CoHereProvider.embed_text` enum `.value` comparison and SDK input type strings.
- Fixed `/api/v1/nlp/index/push/{project_id}` pagination reset bug (`do_reset` now applies only on the first batch).
- Fixed `/api/v1/data/process/{project_id}` `file_id` lookup to accept both MongoDB `ObjectId` and `asset_name`.
- Fixed mutable default arguments and in-place `chat_history` mutation in LLM providers, and added timeouts and exception handling.
- Removed misleading `PGVECTOR` default in `.env.example` until `PGVectorProvider` is implemented.

### Added
- Project CRUD (`/api/v1/projects`), document listing/details/deletion (`/api/v1/data/files`), index deletion (`DELETE /api/v1/nlp/index/{project_id}`), and `/api/v1/health` + `/api/v1/ready`.
- Modular document loaders (`.pdf`, `.txt`, `.md`, `.docx`, `.html`, `.csv`) and configurable chunkers (`recursive`, `character`, `token`).
- Structured source citations, persistent MongoDB conversation memory (`session_id`), metadata filtering, score threshold, and SSE streaming answers.
- Production `Dockerfile`, root `docker-compose.yml` (MongoDB + Qdrant + API), language-agnostic examples (`.NET/C#`, `Node.js`, `Python`), `pytest` suite, and GitHub Actions CI.
- Replaced AGPL-licensed `PyMuPDF` with BSD-3-Clause `pypdf` and added MIT `LICENSE`.
