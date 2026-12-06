// Example: Integrating the RAG Platform REST API from Node.js (18+)
import fs from "node:fs";
import path from "node:path";

const BASE_URL = (process.env.RAG_BASE_URL || "http://localhost:8000/api/v1").replace(/\/$/, "");
const API_KEY = process.env.RAG_API_KEY || "change-me-dev-key";
const PROJECT_ID = "nodejs-demo";

const headers = { "X-API-Key": API_KEY };

async function main() {
  const samplePath = path.resolve("sample.txt");
  if (!fs.existsSync(samplePath)) {
    fs.writeFileSync(samplePath, "Docker Compose runs MongoDB, Qdrant, and the FastAPI RAG API together.");
  }

  // 1. Upload
  const form = new FormData();
  const bytes = fs.readFileSync(samplePath);
  form.append("file", new Blob([bytes], { type: "text/plain" }), "sample.txt");

  const uploadRes = await fetch(`${BASE_URL}/data/upload/${PROJECT_ID}`, {
    method: "POST",
    headers,
    body: form,
  });
  const uploadData = await uploadRes.json();
  console.log("Upload:", uploadData);

  // 2. Process
  const processRes = await fetch(`${BASE_URL}/data/process/${PROJECT_ID}`, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify({ file_id: uploadData.file_id, chunk_size: 500, overlap_size: 50 }),
  });
  console.log("Process:", await processRes.json());

  // 3. Index
  const indexRes = await fetch(`${BASE_URL}/nlp/index/push/${PROJECT_ID}`, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify({ do_reset: 1 }),
  });
  console.log("Index:", await indexRes.json());

  // 4. Ask
  const askRes = await fetch(`${BASE_URL}/nlp/index/answer/${PROJECT_ID}`, {
    method: "POST",
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify({
      text: "What services run in Docker Compose?",
      limit: 3,
      session_id: "node-session-1",
      include_sources: true,
    }),
  });
  console.log("Answer:", await askRes.json());
}

main().catch(console.error);
