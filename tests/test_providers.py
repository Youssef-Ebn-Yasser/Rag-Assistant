from types import SimpleNamespace
from unittest.mock import MagicMock

from bson import ObjectId

from controllers.NLPController import NLPController
from models.db_schemes import DataChunk, Project
from stores.llms.LLMEnums import CoHereEnums, DocumentTypeEnum
from stores.llms.providers.CoHereProvider import CoHereProvider
from stores.llms.providers.OpenAIProvider import OpenAIProvider
from stores.llms.providers.OpenRouterProvider import OpenRouterProvider
from stores.llms.templates.template_parser import TemplateParser
from stores.loaders import ChunkingFactory, DocumentLoaderFactory, DocumentSegment
from stores.vectordb.providers.QdrantDBProvider import QdrantDBProvider


def test_openai_and_openrouter_embedding_shapes_and_safety():
    provider = OpenAIProvider(api_key="test-key")
    provider.set_generation_model("gpt-4o-mini")
    provider.set_embedding_model("text-embedding-3-small", embedding_size=3)

    mock_client = MagicMock()
    mock_client.embeddings.create.return_value = SimpleNamespace(
        data=[SimpleNamespace(embedding=[0.1, 0.2, 0.3])]
    )
    mock_client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))]
    )
    provider.client = mock_client

    vec = provider.embed_text("hello")
    assert isinstance(vec, list)
    assert len(vec) == 3
    assert isinstance(vec[0], float)

    # Verify caller's chat_history list is NOT mutated in-place
    caller_history = [{"role": "system", "content": "be concise"}]
    answer = provider.generate_text("hi", chat_history=caller_history)
    assert answer == "ok"
    assert len(caller_history) == 1

    # Verify dimension mismatch returns None
    mock_client.embeddings.create.return_value = SimpleNamespace(
        data=[SimpleNamespace(embedding=[0.1, 0.2])]
    )
    assert provider.embed_text("wrong-dim") is None

    # Verify OpenRouter handles API exceptions safely without crashing
    router = OpenRouterProvider(api_key="test-key")
    router.set_generation_model("openai/gpt-4o-mini")
    router.client = MagicMock()
    router.client.chat.completions.create.side_effect = RuntimeError("upstream down")
    assert router.generate_text("hello") is None


def test_cohere_provider_uses_string_enums_and_returns_1d_vector():
    provider = CoHereProvider(api_key="test-key")
    provider.set_embedding_model("embed-english-v3.0", embedding_size=3)

    mock_client = MagicMock()
    mock_client.embed.return_value = SimpleNamespace(
        embeddings=SimpleNamespace(float=[[0.5, 0.5, 0.5]])
    )
    provider.client = mock_client

    vec = provider.embed_text("find docs", document_type=DocumentTypeEnum.QUERY.value)
    assert vec == [0.5, 0.5, 0.5]
    call_kwargs = mock_client.embed.call_args.kwargs
    assert call_kwargs["input_type"] == CoHereEnums.QUERY.value
    assert isinstance(call_kwargs["input_type"], str)


def test_document_loaders_and_chunkers(tmp_path):
    md_file = tmp_path / "guide.md"
    md_file.write_text("# Title\n\nParagraph one.\n\nParagraph two.", encoding="utf-8")

    csv_file = tmp_path / "rows.csv"
    csv_file.write_text("name,role\nAlice,Engineer\nBob,Architect", encoding="utf-8")

    html_file = tmp_path / "page.html"
    html_file.write_text("<html><head><script>alert(1)</script></head><body><h1>Hello</h1><p>World</p></body></html>", encoding="utf-8")

    assert "Title" in DocumentLoaderFactory.load(str(md_file))[0].page_content
    assert "Alice" in DocumentLoaderFactory.load(str(csv_file))[0].page_content
    html_text = DocumentLoaderFactory.load(str(html_file))[0].page_content
    assert "Hello" in html_text and "alert" not in html_text

    segments = [DocumentSegment(page_content="A " * 120, metadata={"filename": "guide.md"})]
    for strategy in ("recursive", "character", "token"):
        chunks = ChunkingFactory.split(segments, strategy=strategy, chunk_size=50, overlap_size=10)
        assert len(chunks) >= 2


def test_nlp_controller_batch_indexing_and_qdrant_memory():
    vectordb = QdrantDBProvider(db_client=":memory:", default_vector_size=3, distance_method="cosine")
    vectordb.connect()

    embedder = MagicMock()
    embedder.embedding_size = 3
    embedder.embed_batch.return_value = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
    embedder.embed_text.return_value = [1.0, 0.0, 0.0]

    controller = NLPController(
        vectordb_client=vectordb,
        generation_client=MagicMock(),
        embedding_client=embedder,
        template_parser=TemplateParser(),
    )
    project = Project(id=ObjectId(), tenant_id="t1", project_id="p1")
    chunks = [
        DataChunk(id=ObjectId(), tenant_id="t1", chunk_text="alpha", chunk_project_id=project.id, chunk_metadata={"filename": "a.txt"}),
        DataChunk(id=ObjectId(), tenant_id="t1", chunk_text="beta", chunk_project_id=project.id, chunk_metadata={"filename": "b.txt"}),
    ]
    ok = controller.index_into_vector_db(project=project, chunks=chunks, chunks_ids=[str(c.id) for c in chunks], do_reset=True)
    assert ok is True

    hits = controller.search_vector_db_collection(project=project, text="alpha", limit=1)
    assert len(hits) == 1
    assert hits[0].text == "alpha"
    assert hits[0].filename == "a.txt"
