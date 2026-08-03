"""MCP server exposing `kb_search` and `kb_ingest` tools over a persistent
Chroma vector store.

Run directly: `python -m magent.mcp_tools.knowledge_base_server`
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from magent.config import get_settings
from magent.guardrails import redact_pii
from magent.logging_config import configure_logging
from magent.mcp_tools.knowledge_base_logic import (
    KBDocument,
    format_hits_for_llm,
    get_collection,
    ingest_documents,
    kb_search,
)
from magent.mcp_tools.server_factory import build_app, run

settings = get_settings()
logger = configure_logging("mcp-knowledge-base")

mcp = FastMCP(
    "knowledge_base",
    instructions="Semantic search over ingested reference documents. Prefer this over "
    "web_search for questions answerable from the curated knowledge base.",
    host=settings.mcp_knowledge_base_host,
    port=settings.mcp_knowledge_base_port,
    stateless_http=True,
    json_response=True,
)

_collection = get_collection(
    persist_dir=settings.chroma_persist_dir,
    embedding_provider=settings.embedding_provider,
    openai_api_key=settings.openai_api_key,
)


@mcp.tool(name="kb_search")
def kb_search_tool(query: str, top_k: int = 4) -> str:
    """Search the knowledge base for text relevant to `query` and return the
    top `top_k` matches with their source and similarity distance."""
    hits = kb_search(_collection, query, top_k=top_k)
    logger.info("kb_search_call", query=query, hits=len(hits))
    return format_hits_for_llm(hits)


@mcp.tool(name="kb_ingest")
def kb_ingest_tool(text: str, source: str, doc_id: str) -> str:
    """Add a document to the knowledge base under the given `doc_id`, tagged
    with `source` metadata. PII is redacted before storage."""
    clean_text = redact_pii(text)
    count = ingest_documents(
        _collection, [KBDocument(id=doc_id, text=clean_text, metadata={"source": source})]
    )
    logger.info("kb_ingest_call", doc_id=doc_id, source=source)
    return f"ingested {count} document(s)"


app = build_app(mcp, auth_token=settings.mcp_auth_token)

if __name__ == "__main__":
    run(app, host=settings.mcp_knowledge_base_host, port=settings.mcp_knowledge_base_port)
