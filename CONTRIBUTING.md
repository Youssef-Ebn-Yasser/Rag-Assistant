# Contributing to RAG Platform

Thank you for your interest in contributing!

## Development Workflow
1. Fork the repository and create a feature branch from `main`.
2. Copy `.env.example` to `.env` (never commit `.env` or real API keys).
3. Install runtime and dev dependencies:
   ```bash
   pip install -r src/requirements.txt -r requirements-dev.txt
   ```
4. Make small, focused changes with tests covering new behavior or bug fixes.
5. Run checks before opening a pull request:
   ```bash
   ruff check src tests
   pytest -v
   ```

## Guidelines
- Keep core RAG logic decoupled from specific vendors behind provider interfaces (`LLMInterface`, `VectorDBInterface`).
- Do not claim a provider or feature is supported unless it is implemented and covered by tests.
- Maintain multi-tenant isolation (`tenant_id`) across all data paths.
