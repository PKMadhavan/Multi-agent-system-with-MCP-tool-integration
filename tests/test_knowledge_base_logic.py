from magent.mcp_tools.knowledge_base_logic import (
    KBDocument,
    format_hits_for_llm,
    get_collection,
    ingest_documents,
    kb_search,
)


def _seeded_collection(tmp_chroma_dir):
    collection = get_collection(persist_dir=tmp_chroma_dir, embedding_provider="local", openai_api_key=None)
    ingest_documents(
        collection,
        [
            KBDocument(
                id="carbon",
                text="Carbon pricing puts a cost on emitting greenhouse gases through a carbon tax.",
                metadata={"source": "carbon_pricing.md"},
            ),
            KBDocument(
                id="storage",
                text="Grid-scale battery storage helps balance intermittent renewable generation.",
                metadata={"source": "grid_storage.md"},
            ),
        ],
    )
    return collection


def test_ingest_and_search_returns_relevant_document(tmp_chroma_dir):
    collection = _seeded_collection(tmp_chroma_dir)
    hits = kb_search(collection, "What is a carbon tax?", top_k=2)
    assert hits
    assert hits[0].metadata["source"] == "carbon_pricing.md"


def test_search_empty_collection_returns_no_hits(tmp_chroma_dir):
    collection = get_collection(persist_dir=tmp_chroma_dir, embedding_provider="local", openai_api_key=None)
    hits = kb_search(collection, "anything", top_k=3)
    assert hits == []


def test_format_hits_for_llm_labels_empty_results():
    assert "No relevant documents" in format_hits_for_llm([])


def test_format_hits_for_llm_includes_source(tmp_chroma_dir):
    collection = _seeded_collection(tmp_chroma_dir)
    hits = kb_search(collection, "battery storage", top_k=1)
    formatted = format_hits_for_llm(hits)
    assert "grid_storage.md" in formatted
