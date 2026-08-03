"""Business logic for the knowledge_base (RAG) tool.

Embeddings are pluggable via `EMBEDDING_PROVIDER`:

* `openai` -- `text-embedding-3-small` via the OpenAI API (production).
* `local`  -- a deterministic, dependency-free hashing embedding with no
  network calls (default; keeps `make eval` and CI runnable with zero
  external dependencies). It is semantically weak by design -- it exists
  to exercise the retrieval pipeline end-to-end offline, not to be a
  production embedding model.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path

import chromadb
from chromadb.api.models.Collection import Collection
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

_DIM = 256
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_COLLECTION_NAME = "knowledge_base"


class LocalHashingEmbeddingFunction(EmbeddingFunction[Documents]):
    """Deterministic bag-of-hashed-tokens embedding. See module docstring."""

    def __init__(self) -> None:
        pass

    def get_config(self) -> dict:
        return {}

    @staticmethod
    def build_from_config(config: dict) -> "LocalHashingEmbeddingFunction":
        return LocalHashingEmbeddingFunction()

    def __call__(self, input: Documents) -> Embeddings:
        return [self._embed_one(text) for text in input]

    def embed_query(self, input: Documents) -> Embeddings:
        # Same embedding space for documents and queries -- this hashing
        # scheme has no document/query asymmetry to exploit.
        return self.__call__(input)

    def name(self) -> str:  # required by chromadb's EmbeddingFunction protocol
        return "local-hashing-256"

    @staticmethod
    def _embed_one(text: str) -> list[float]:
        vec = [0.0] * _DIM
        for token in _TOKEN_RE.findall(text.lower()):
            digest = int(hashlib.md5(token.encode()).hexdigest(), 16)
            idx = digest % _DIM
            sign = 1.0 if (digest // _DIM) % 2 == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


def get_embedding_function(provider: str, openai_api_key: str | None):
    if provider == "openai":
        if not openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai")
        from chromadb.utils.embedding_functions.openai_embedding_function import (
            OpenAIEmbeddingFunction,
        )

        return OpenAIEmbeddingFunction(api_key=openai_api_key, model_name="text-embedding-3-small")
    return LocalHashingEmbeddingFunction()


def get_collection(*, persist_dir: str, embedding_provider: str, openai_api_key: str | None) -> Collection:
    Path(persist_dir).mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=persist_dir)
    embedding_fn = get_embedding_function(embedding_provider, openai_api_key)
    return client.get_or_create_collection(name=_COLLECTION_NAME, embedding_function=embedding_fn)


@dataclass
class KBDocument:
    id: str
    text: str
    metadata: dict


def ingest_documents(collection: Collection, documents: list[KBDocument]) -> int:
    if not documents:
        return 0
    collection.upsert(
        ids=[d.id for d in documents],
        documents=[d.text for d in documents],
        metadatas=[d.metadata for d in documents],
    )
    return len(documents)


@dataclass
class KBSearchHit:
    text: str
    metadata: dict
    distance: float


def kb_search(collection: Collection, query: str, *, top_k: int = 4) -> list[KBSearchHit]:
    if not query or not query.strip():
        raise ValueError("query must not be empty")
    if collection.count() == 0:
        return []

    top_k = max(1, min(top_k, 10))
    result = collection.query(query_texts=[query], n_results=min(top_k, collection.count()))

    hits: list[KBSearchHit] = []
    docs = result.get("documents") or [[]]
    metas = result.get("metadatas") or [[]]
    dists = result.get("distances") or [[]]
    for text, meta, dist in zip(docs[0], metas[0], dists[0]):
        hits.append(KBSearchHit(text=text, metadata=meta or {}, distance=dist))
    return hits


def format_hits_for_llm(hits: list[KBSearchHit]) -> str:
    if not hits:
        return "No relevant documents were found in the knowledge base for this query."
    lines = ["Retrieved context:"]
    for i, hit in enumerate(hits, start=1):
        source = hit.metadata.get("source", "unknown")
        lines.append(f"[{i}] (source: {source}, distance: {hit.distance:.3f})\n{hit.text}")
    return "\n\n".join(lines)
