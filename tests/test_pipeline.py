"""
Unit tests for DocuMind RAG Pipeline.
Run with: pytest tests/ -v
"""

import pytest
from unittest.mock import MagicMock, patch
from src.utils import format_sources, truncate_text, clean_text


# ── Utils tests ───────────────────────────────────────────────────────────────

def test_format_sources_empty():
    assert format_sources([]) == ""

def test_format_sources_single():
    assert format_sources([3]) == "Source: page 3"

def test_format_sources_multiple():
    result = format_sources([1, 3, 7])
    assert "1" in result and "3" in result and "7" in result

def test_truncate_text_short():
    text = "Hello world"
    assert truncate_text(text, max_chars=100) == text

def test_truncate_text_long():
    text = "word " * 100
    result = truncate_text(text, max_chars=30)
    assert len(result) <= 35  # allow for ellipsis
    assert result.endswith("...")

def test_clean_text():
    messy = "  hello   world  \n\n  test  "
    assert clean_text(messy) == "hello world test"


# ── RAG Pipeline tests ────────────────────────────────────────────────────────

class TestRAGPipeline:

    @patch("src.rag_pipeline.OpenAIEmbeddings")
    @patch("src.rag_pipeline.ChatOpenAI")
    def test_init(self, mock_llm, mock_embeddings):
        from src.rag_pipeline import RAGPipeline
        rag = RAGPipeline(api_key="test-key", chunk_size=400, top_k=3)
        assert rag.chunk_size == 400
        assert rag.top_k == 3
        assert rag.vectorstore is None

    @patch("src.rag_pipeline.OpenAIEmbeddings")
    @patch("src.rag_pipeline.ChatOpenAI")
    def test_query_without_document_raises(self, mock_llm, mock_embeddings):
        from src.rag_pipeline import RAGPipeline
        rag = RAGPipeline(api_key="test-key")
        with pytest.raises(ValueError, match="No document loaded"):
            rag.query("What is this about?")

    @patch("src.rag_pipeline.OpenAIEmbeddings")
    @patch("src.rag_pipeline.ChatOpenAI")
    def test_no_temperature_passed_to_reasoning_model(self, mock_llm, mock_embeddings):
        from src.rag_pipeline import RAGPipeline
        RAGPipeline(api_key="test-key")
        kwargs = mock_llm.call_args.kwargs
        assert "temperature" not in kwargs
        assert kwargs["reasoning_effort"]

    def test_history_is_capped_and_skips_clarifications(self):
        from src.rag_pipeline import RAGPipeline, MAX_HISTORY_MESSAGES
        msgs = [{"role": "user", "content": f"q{i}"} for i in range(20)]
        msgs.append({"role": "assistant", "content": "Could you clarify", "needs_clarification": True})
        text = RAGPipeline._format_history(msgs)
        assert len(text.splitlines()) == MAX_HISTORY_MESSAGES
        assert "clarify" not in text and "q19" in text

    def test_doc_extension_rejected(self):
        from src.rag_pipeline import RAGPipeline
        with pytest.raises(ValueError, match="Unsupported"):
            RAGPipeline._load_file("old_file.doc")


# ── End-to-end test with a fake model and fake embeddings (no API calls) ─────

def _fake_pipeline(tmp_path, responses, top_k=2):
    from langchain_core.embeddings import DeterministicFakeEmbedding
    from langchain_core.language_models import FakeListChatModel
    from src.rag_pipeline import RAGPipeline

    with patch("src.rag_pipeline.OpenAIEmbeddings"), patch("src.rag_pipeline.ChatOpenAI"):
        rag = RAGPipeline(api_key="test-key", chunk_size=200, top_k=top_k)
    rag.embeddings = DeterministicFakeEmbedding(size=32)
    rag.llm = FakeListChatModel(responses=responses)

    # Minimal one-page PDF
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    pdf = tmp_path / "doc.pdf"
    with open(pdf, "wb") as f:
        writer.write(f)
    return rag, pdf


def test_end_to_end_answer_with_sources(tmp_path):
    from langchain_core.documents import Document
    rag, pdf = _fake_pipeline(tmp_path, ["ANSWERABLE", "The fee is **£40** (p.2)."])
    pages = [Document(page_content="Intro text about the scheme. " * 5, metadata={"page": 0}),
             Document(page_content="The annual fee is £40 per member. " * 5, metadata={"page": 1})]
    with patch.object(type(rag), "_load_file", staticmethod(lambda p: pages)):
        n = rag.load_document(str(pdf))
    assert n > 0
    result = rag.query("What is the fee?")
    assert result["answer"].startswith("The fee")
    assert not result["needs_clarification"] and not result["not_found"]
    assert len(result["sources"]) == 2 and len(result["contexts"]) == 2
    assert all(s["label"].startswith("p.") for s in result["sources"])


def test_end_to_end_clarify_and_not_found(tmp_path):
    from langchain_core.documents import Document
    from src.rag_pipeline import NOT_FOUND_MESSAGE
    rag, pdf = _fake_pipeline(tmp_path, [
        "CLARIFY: What would you like me to explain?",
        "ANSWERABLE", NOT_FOUND_MESSAGE,
    ])
    pages = [Document(page_content="Some text. " * 30, metadata={"page": 0})]
    with patch.object(type(rag), "_load_file", staticmethod(lambda p: pages)):
        rag.load_document(str(pdf))
    r1 = rag.query("explain")
    assert r1["needs_clarification"] and r1["sources"] == []
    r2 = rag.query("What is the capital of France?")
    assert r2["not_found"]


def test_follow_up_is_rewritten_for_retrieval(tmp_path):
    from langchain_core.documents import Document
    rag, pdf = _fake_pipeline(tmp_path, [
        "ANSWERABLE: educational background degrees",
        "MSc Data Science (p.2).",
    ])
    pages = [Document(page_content="Experience at a company. " * 20, metadata={"page": 0}),
             Document(page_content="Education: MSc Data Science. " * 20, metadata={"page": 1})]
    with patch.object(type(rag), "_load_file", staticmethod(lambda p: pages)):
        rag.load_document(str(pdf))
    searched = []
    original = rag.retrieve
    rag.retrieve = lambda q: searched.append(q) or original(q)
    history = [{"role": "user", "content": "his education?"},
               {"role": "assistant", "content": "MSc Data Science (p.2)."}]
    result = rag.query("explain", chat_history=history)
    assert searched == ["explain", "educational background degrees"]
    assert result["search_query"] == "educational background degrees"


def test_neighbour_expansion_keeps_ranking_and_adds_adjacent_chunks(tmp_path):
    from langchain_core.documents import Document
    from src.rag_pipeline import RAGPipeline, EXPAND_TOP_N
    with patch("src.rag_pipeline.OpenAIEmbeddings"), patch("src.rag_pipeline.ChatOpenAI"):
        rag = RAGPipeline(api_key="k", top_k=5)
    rag.chunks = [Document(page_content=f"chunk {i}", metadata={"chunk_id": i, "page": 0}) for i in range(20)]
    hits = [rag.chunks[i] for i in (10, 3, 15, 7, 18)]
    out = rag._expand_with_neighbours(hits)
    ids = [d.metadata["chunk_id"] for d in out]
    # Top-3 hits get neighbours, grouped and ordered by best hit rank
    assert ids[:3] == [9, 10, 11] and ids[3:6] == [2, 3, 4] and ids[6:9] == [14, 15, 16]
    # Lower-ranked hits are kept as-is, without neighbours
    assert 7 in ids and 18 in ids and 6 not in ids and 19 not in ids
    assert sum(not d.metadata["neighbour"] for d in out) == 5
    assert EXPAND_TOP_N == 3


def test_overlap_is_removed_when_joining_adjacent_chunks():
    from src.rag_pipeline import _strip_overlap
    prev = "The employer must not take money from their final pay unless"
    cur = "from their final pay unless it's been agreed beforehand in writing."
    assert _strip_overlap(prev, cur) == "it's been agreed beforehand in writing."
    assert _strip_overlap("abc", "xyz") == "xyz"


def test_parse_search_query_fallbacks():
    from src.rag_pipeline import RAGPipeline
    assert RAGPipeline._parse_search_query("ANSWERABLE", "q?") == "q?"
    assert RAGPipeline._parse_search_query('ANSWERABLE: "fees"', "q?") == "fees"
    assert RAGPipeline._parse_search_query("ANSWERABLE:   ", "q?") == "q?"


def test_sample_document_is_readable():
    from pypdf import PdfReader
    reader = PdfReader("samples/uk_holiday_entitlement_guide.pdf")
    text = " ".join(p.extract_text() for p in reader.pages)
    assert len(reader.pages) >= 5
    assert "5.6 weeks" in text and "Open Government Licence" in text


def test_empty_document_rejected(tmp_path):
    from langchain_core.documents import Document
    rag, pdf = _fake_pipeline(tmp_path, ["x"])
    with patch.object(type(rag), "_load_file", staticmethod(lambda p: [Document(page_content="  ")])):
        with pytest.raises(ValueError, match="No readable text"):
            rag.load_document(str(pdf))


def test_word_documents_use_excerpt_labels(tmp_path):
    from langchain_core.documents import Document
    rag, _ = _fake_pipeline(tmp_path, ["ANSWERABLE", "Answer (excerpt 1)."])
    docx = tmp_path / "doc.docx"
    docx.write_bytes(b"")
    pages = [Document(page_content="Word content here. " * 20, metadata={"source": "doc.docx"})]
    with patch.object(type(rag), "_load_file", staticmethod(lambda p: pages)):
        rag.load_document(str(docx))
    result = rag.query("What is here?")
    assert all(s["label"].startswith("excerpt") for s in result["sources"])
    assert result["source_pages"] == []
