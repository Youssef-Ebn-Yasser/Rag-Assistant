import io

TENANT_A_HEADERS = {"X-API-Key": "tenant-a-key"}
TENANT_B_HEADERS = {"Authorization": "Bearer tenant-b-key"}


def test_system_health_and_readiness(isolated_app):
    client, _, _, _ = isolated_app
    assert client.get("/api/v1/health").status_code == 200
    ready = client.get("/api/v1/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"


def test_authentication_and_tenant_isolation(isolated_app):
    client, _, _, _ = isolated_app

    # Missing & invalid credentials rejected
    assert client.get("/api/v1/projects").status_code == 401
    assert client.get("/api/v1/projects", headers={"X-API-Key": "wrong"}).status_code == 401

    # Tenant A creates a project
    res = client.post(
        "/api/v1/projects",
        headers=TENANT_A_HEADERS,
        json={"project_id": "shared-name", "name": "Tenant A Project"},
    )
    assert res.status_code == 201

    # Tenant B cannot see or search Tenant A's project
    assert client.get("/api/v1/projects/shared-name", headers=TENANT_B_HEADERS).status_code == 404
    assert client.get("/api/v1/data/files/shared-name", headers=TENANT_B_HEADERS).status_code == 404
    assert (
        client.post(
            "/api/v1/nlp/index/search/shared-name",
            headers=TENANT_B_HEADERS,
            json={"text": "secret", "limit": 3},
        ).status_code
        == 404
    )


def test_upload_validation_and_path_traversal(isolated_app):
    client, _, _, _ = isolated_app

    # Invalid project_id blocked
    res = client.post(
        "/api/v1/data/upload/..%2Fescape",
        headers=TENANT_A_HEADERS,
        files={"file": ("doc.txt", b"hello", "text/plain")},
    )
    assert res.status_code in (400, 404)

    # Unsupported extension rejected
    res = client.post(
        "/api/v1/data/upload/proj1",
        headers=TENANT_A_HEADERS,
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
    )
    assert res.status_code == 400
    assert res.json()["signal"] == "file_type_not_supported"

    # Oversized upload rejected (>1MB configured in test fixture)
    oversized = b"x" * (1024 * 1024 + 100)
    res = client.post(
        "/api/v1/data/upload/proj1",
        headers=TENANT_A_HEADERS,
        files={"file": ("big.txt", oversized, "text/plain")},
    )
    assert res.status_code in (400, 413)


def test_full_rag_pipeline_pagination_reset_citations_memory_and_deletion(isolated_app):
    client, _, _, _ = isolated_app
    project_id = "kb-main"

    # 1. Create & update project
    assert (
        client.post(
            "/api/v1/projects",
            headers=TENANT_A_HEADERS,
            json={"project_id": project_id, "name": "Initial"},
        ).status_code
        == 201
    )
    assert (
        client.patch(
            f"/api/v1/projects/{project_id}",
            headers=TENANT_A_HEADERS,
            json={"name": "Knowledge Base"},
        ).status_code
        == 200
    )

    # 2. Upload document (>50 chunks when split at size 50 to test multi-page do_reset=1!)
    sentences = [f"Sentence {i}: FastAPI and Qdrant power the language-agnostic RAG platform." for i in range(65)]
    content = "\n".join(sentences).encode("utf-8")

    upload_res = client.post(
        f"/api/v1/data/upload/{project_id}",
        headers=TENANT_A_HEADERS,
        files={"file": ("architecture.txt", io.BytesIO(content), "text/plain")},
    )
    assert upload_res.status_code == 200
    file_id = upload_res.json()["file_id"]

    # 3. Process using returned ObjectId file_id
    proc_res = client.post(
        f"/api/v1/data/process/{project_id}",
        headers=TENANT_A_HEADERS,
        json={"file_id": file_id, "chunk_size": 70, "overlap_size": 10, "chunking_strategy": "recursive"},
    )
    assert proc_res.status_code == 200
    inserted_chunks = proc_res.json()["inserted_chunks"]
    assert inserted_chunks > 50  # forces >1 page (page_size=50) in /index/push

    # 4. Push with do_reset=1 and verify ALL >50 chunks remain indexed (not just last page)
    push_res = client.post(
        f"/api/v1/nlp/index/push/{project_id}",
        headers=TENANT_A_HEADERS,
        json={"do_reset": 1},
    )
    assert push_res.status_code == 200
    assert push_res.json()["inserted_items_count"] == inserted_chunks

    info_res = client.get(f"/api/v1/nlp/index/info/{project_id}", headers=TENANT_A_HEADERS)
    assert info_res.status_code == 200
    assert info_res.json()["exists"] is True
    assert info_res.json()["collection_info"]["points_count"] == inserted_chunks

    # 5. Semantic search with metadata filter
    search_res = client.post(
        f"/api/v1/nlp/index/search/{project_id}",
        headers=TENANT_A_HEADERS,
        json={"text": "FastAPI Qdrant RAG", "limit": 3, "filters": {"document_id": file_id}},
    )
    assert search_res.status_code == 200
    results = search_res.json()["results"]
    assert len(results) == 3
    assert all(r["document_id"] == file_id for r in results)

    # 6. Answer with source citations + multi-turn conversation memory
    ans1 = client.post(
        f"/api/v1/nlp/index/answer/{project_id}",
        headers=TENANT_A_HEADERS,
        json={"text": "What powers the platform?", "limit": 3, "session_id": "s1", "include_sources": True},
    )
    assert ans1.status_code == 200
    body1 = ans1.json()
    assert body1["signal"] == "rag_answer_success"
    assert len(body1["sources"]) == 3
    assert body1["sources"][0]["filename"] == "architecture.txt"
    assert body1["sources"][0]["document_id"] == file_id

    # Second turn in same session includes prior user/assistant messages in chat_history
    ans2 = client.post(
        f"/api/v1/nlp/index/answer/{project_id}",
        headers=TENANT_A_HEADERS,
        json={"text": "Summarize that.", "limit": 2, "session_id": "s1"},
    )
    assert ans2.status_code == 200
    assert len(ans2.json()["chat_history"]) == 3  # system + prior user + prior assistant

    # 7. SSE streaming answer
    stream_res = client.post(
        f"/api/v1/nlp/index/answer/{project_id}/stream",
        headers=TENANT_A_HEADERS,
        json={"text": "Stream check", "limit": 2},
    )
    assert stream_res.status_code == 200
    assert "event: sources" in stream_res.text
    assert "event: token" in stream_res.text
    assert "event: done" in stream_res.text

    # 8. Delete document -> cleans disk, Mongo chunks, and Qdrant vectors
    del_file_res = client.delete(f"/api/v1/data/files/{project_id}/{file_id}", headers=TENANT_A_HEADERS)
    assert del_file_res.status_code == 200
    assert del_file_res.json()["deleted_chunks"] == inserted_chunks

    info_after = client.get(f"/api/v1/nlp/index/info/{project_id}", headers=TENANT_A_HEADERS)
    assert info_after.json()["collection_info"]["points_count"] == 0

    # 9. Delete index & project
    assert client.delete(f"/api/v1/nlp/index/{project_id}", headers=TENANT_A_HEADERS).status_code == 200
    assert client.delete(f"/api/v1/projects/{project_id}", headers=TENANT_A_HEADERS).status_code == 200


def test_external_provider_failure_returns_clean_error(isolated_app):
    client, _, llm_client, _ = isolated_app
    project_id = "fail-test"

    upload = client.post(
        f"/api/v1/data/upload/{project_id}",
        headers=TENANT_A_HEADERS,
        files={"file": ("note.txt", b"Some text for failure test.", "text/plain")},
    )
    file_id = upload.json()["file_id"]
    client.post(
        f"/api/v1/data/process/{project_id}",
        headers=TENANT_A_HEADERS,
        json={"file_id": file_id},
    )

    llm_client.fail_embedding = True
    push = client.post(
        f"/api/v1/nlp/index/push/{project_id}",
        headers=TENANT_A_HEADERS,
        json={"do_reset": 1},
    )
    assert push.status_code == 502
    assert push.json()["signal"] == "insert_into_vectordb_error"

    llm_client.fail_embedding = False
    assert (
        client.post(
            f"/api/v1/nlp/index/push/{project_id}",
            headers=TENANT_A_HEADERS,
            json={"do_reset": 1},
        ).status_code
        == 200
    )

    llm_client.fail_generation = True
    ans = client.post(
        f"/api/v1/nlp/index/answer/{project_id}",
        headers=TENANT_A_HEADERS,
        json={"text": "Will this fail gracefully?", "limit": 2},
    )
    assert ans.status_code == 502
    assert ans.json()["signal"] == "rag_answer_error"
