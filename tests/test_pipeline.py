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
