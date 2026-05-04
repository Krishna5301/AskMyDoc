"""
Utility functions for DocuMind RAG pipeline.
"""

from typing import List


def format_sources(source_pages: List[int]) -> str:
    """Format source page numbers into readable string."""
    if not source_pages:
        return ""
    if len(source_pages) == 1:
        return f"Source: page {source_pages[0]}"
    return f"Sources: pages {', '.join(map(str, source_pages))}"


def truncate_text(text: str, max_chars: int = 300) -> str:
    """Truncate text for display with ellipsis."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rsplit(" ", 1)[0] + "..."


def clean_text(text: str) -> str:
    """Basic text cleaning for display."""
    return " ".join(text.split())
