# RAG Platform — Language-Agnostic Open-Source RAG Infrastructure

A containerized, API-first Retrieval-Augmented Generation (RAG) service that any application—written in **C#/.NET, Node.js/TypeScript, Python, Java, Go, or PHP**—can integrate over HTTP/JSON and Docker without embedding Python or vector database internals.

> **Status**: Early foundational milestone. Core ingestion, chunking, indexing, vector search, grounded RAG Q&A with source citations, conversation memory, API key multi-tenancy, and Docker deployment are implemented. See [`docs/IMPLEMENTATION_ROADMAP.md`](docs/IMPLEMENTATION_ROADMAP.md) for planned features.

---

## Architecture Overview

```text
+-------------------+       HTTP / JSON + X-API-Key       +--------------------------+
|  Client Apps      | ----------------------------------> |   FastAPI RAG API        |
| (.NET, Node, Py)  | <---------------------------------- |   (/api/v1)              |
+-------------------+      Answers, Citations & SSE       +--------------------------+
                                                              |                 |
                                            Metadata, Chunks  |                 | Dense Vectors
                                            & Conversations   v                 v
                                                        +----------+      +----------+
                                                        | MongoDB  |      |  Qdrant  |
                                                        +----------+      +----------+
```

### Supported Backends & Formats
- **Generation & Embedding Providers**: OpenAI, OpenRouter, Cohere (configured independently via `GENERATION_BACKEND` and `EMBEDDING_BACKEND`).
- **Vector Database**: Qdrant (remote Docker service via `VECTOR_DB_URL` or local embedded path for development). *PostgreSQL + pgvector is planned and not yet implemented.*
- **Document Loaders**: `.pdf`, `.txt`, `.md`, `.docx`, `.html`/`.htm`, `.csv`.
- **Chunking Strategies**: `recursive`, `character`, and `token`.

---

## Quick Start (Docker Compose)

```bash
git clone <repository-url>
cd Rag

cp .env.example .env
# Edit .env to set your API_KEYS and LLM provider credentials (e.g. OPENAI_API_KEY or OPENROUTER_API_KEY)

docker compose up -d
```

Once healthy:
- Interactive OpenAPI docs: `http://localhost:8000/docs`
- Liveness check: `GET http://localhost:8000/api/v1/health`
- Readiness check: `GET http://localhost:8000/api/v1/ready`

To stop the stack (preserving persistent MongoDB, Qdrant, and upload volumes):
```bash
docker compose down
```

---

## API Workflow Example (HTTP / curl)

All resource endpoints require `X-API-Key: <key>` (or `Authorization: Bearer <key>`) when `AUTH_ENABLED=true`.

```bash
# 1. Upload a document
curl -X POST http://localhost:8000/api/v1/data/upload/demo-project \
  -H "X-API-Key: change-me-dev-key" \
  -F "file=@./sample.txt"

# 2. Process & chunk the document (pass the returned file_id)
curl -X POST http://localhost:8000/api/v1/data/process/demo-project \
  -H "X-API-Key: change-me-dev-key" \
  -H "Content-Type: application/json" \
  -d '{"file_id":"<FILE_ID>","chunk_size":500,"overlap_size":50,"chunking_strategy":"recursive"}'

# 3. Embed & push chunks to Qdrant
curl -X POST http://localhost:8000/api/v1/nlp/index/push/demo-project \
  -H "X-API-Key: change-me-dev-key" \
  -H "Content-Type: application/json" \
  -d '{"do_reset":1}'

# 4. Ask a question with citations & session memory
curl -X POST http://localhost:8000/api/v1/nlp/index/answer/demo-project \
  -H "X-API-Key: change-me-dev-key" \
  -H "Content-Type: application/json" \
  -d '{"text":"What does the document describe?","limit":3,"session_id":"conv-1","include_sources":true}'
```

See language-specific integration examples in [`examples/`](examples/):
- [C# / .NET 8 Example](examples/dotnet/Program.cs)
- [Node.js Example](examples/nodejs/index.mjs)
- [Python Example](examples/python/client.py)
- [Full API Reference](docs/api/API_REFERENCE.md)

---

## Local Development & Testing

```bash
python -m venv .venv
# Activate venv, then:
pip install -r src/requirements.txt -r requirements-dev.txt

# Run automated unit & integration tests (uses isolated in-memory doubles)
pytest -v

# Run linter
ruff check src tests
```

---

## Security & Multi-Tenancy

- Configure `API_KEYS` as comma-separated `secret_key:tenant_id` entries (e.g., `key_a:acme,key_b:globex`).
- Every project, uploaded document, chunk, vector collection, and conversation is strictly scoped to the authenticated `tenant_id`.
- See [`SECURITY.md`](SECURITY.md) for vulnerability reporting and known limitations.

---

## Contributing, License & Roadmap

- Licensed under the [MIT License](LICENSE).
- Contributions welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
- Detailed architecture and milestone plans are in [`docs/IMPLEMENTATION_ROADMAP.md`](docs/IMPLEMENTATION_ROADMAP.md).
