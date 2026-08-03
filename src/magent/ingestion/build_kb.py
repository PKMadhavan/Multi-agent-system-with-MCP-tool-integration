"""Batch-loads the markdown files in `data/knowledge_base/` into the
persistent Chroma collection.

This talks to the vector store directly rather than going through the
`kb_ingest` MCP tool -- a bulk offline load job and a single agent-invoked
document ingestion are different operations with different performance
needs, so it's a deliberate choice to keep the batch path direct while
still sharing the same underlying `knowledge_base_logic` module (and
therefore the same collection) as the MCP server.

Run: `python -m magent.ingestion.build_kb`
"""
from __future__ import annotations

from pathlib import Path

from magent.config import get_settings
from magent.logging_config import configure_logging
from magent.mcp_tools.knowledge_base_logic import KBDocument, get_collection, ingest_documents

logger = configure_logging("ingestion")


def _chunk_markdown(text: str, source: str) -> list[KBDocument]:
    """Split on blank lines into paragraph-ish chunks. Good enough for the
    short reference docs shipped with this project; swap in a proper
    recursive/semantic chunker for larger real-world corpora."""
    chunks = [c.strip() for c in text.split("\n\n") if c.strip()]
    docs = []
    for i, chunk in enumerate(chunks):
        docs.append(KBDocument(id=f"{source}::{i}", text=chunk, metadata={"source": source}))
    return docs


def build_kb() -> int:
    settings = get_settings()
    collection = get_collection(
        persist_dir=settings.chroma_persist_dir,
        embedding_provider=settings.embedding_provider,
        openai_api_key=settings.openai_api_key,
    )

    source_dir = Path(settings.kb_source_dir)
    total = 0
    for path in sorted(source_dir.glob("*.md")):
        docs = _chunk_markdown(path.read_text(encoding="utf-8"), source=path.name)
        count = ingest_documents(collection, docs)
        logger.info("kb_file_ingested", file=path.name, chunks=count)
        total += count

    logger.info("kb_build_complete", total_chunks=total, persist_dir=settings.chroma_persist_dir)
    return total


if __name__ == "__main__":
    build_kb()
