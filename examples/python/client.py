"""Example: Integrating the RAG Platform REST API from a Python client."""

import os
import tempfile
import httpx

BASE_URL = os.getenv("RAG_BASE_URL", "http://localhost:8000/api/v1").rstrip("/")
API_KEY = os.getenv("RAG_API_KEY", "change-me-dev-key")
PROJECT_ID = "python-demo"
HEADERS = {"X-API-Key": API_KEY}


def main():
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tmp:
        tmp.write("The RAG Platform supports PDF, TXT, Markdown, DOCX, HTML, and CSV files.")
        sample_path = tmp.name

    with httpx.Client(timeout=30.0) as client:
        with open(sample_path, "rb") as f:
            upload_res = client.post(
                f"{BASE_URL}/data/upload/{PROJECT_ID}",
                headers=HEADERS,
                files={"file": ("sample.txt", f, "text/plain")},
            )
        upload_res.raise_for_status()
        file_id = upload_res.json()["file_id"]

        client.post(
            f"{BASE_URL}/data/process/{PROJECT_ID}",
            headers=HEADERS,
            json={"file_id": file_id, "chunk_size": 500, "overlap_size": 50},
        ).raise_for_status()

        client.post(
            f"{BASE_URL}/nlp/index/push/{PROJECT_ID}",
            headers=HEADERS,
            json={"do_reset": 1},
        ).raise_for_status()

        answer_res = client.post(
            f"{BASE_URL}/nlp/index/answer/{PROJECT_ID}",
            headers=HEADERS,
            json={"text": "Which file formats are supported?", "limit": 3, "include_sources": True},
        )
        answer_res.raise_for_status()
        print(answer_res.json())


if __name__ == "__main__":
    main()
