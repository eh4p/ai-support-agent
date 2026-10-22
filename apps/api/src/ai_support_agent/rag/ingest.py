"""Idempotent, incremental local ingestion; no OpenAI dependency or paid requests."""

import argparse
import hashlib
import json
from typing import Any

from llama_index.core import StorageContext, VectorStoreIndex
from llama_index.core.embeddings import BaseEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore

from ai_support_agent.core.config import Settings
from ai_support_agent.core.errors import RetrievalError
from ai_support_agent.rag.corpus import CHUNK_OVERLAP, CHUNK_SIZE, load_nodes
from ai_support_agent.rag.store import COLLECTION, client, embedding
from ai_support_agent.tools.pricing import Pricing


def ingest(
    settings: Settings,
    rebuild: bool = False,
    embed_model: BaseEmbedding | None = None,
) -> dict[str, Any]:
    """Insert changed nodes, remove stale IDs, and skip unchanged embeddings entirely."""
    corpus = settings.resolve(settings.corpus_path)
    nodes = load_nodes(corpus)
    expected = Pricing(settings.resolve(settings.pricing_path)).markdown()
    if (corpus / "pricing.md").read_text() != expected:
        raise RetrievalError(
            "Pricing prose differs from pricing.json; run scripts/render_pricing.py."
        )
    fingerprint = hashlib.sha256(
        (
            settings.embedding_model
            + str(CHUNK_SIZE)
            + str(CHUNK_OVERLAP)
            + "".join(node.id_ for node in nodes)
        ).encode()
    ).hexdigest()
    db = client(settings)
    path = settings.resolve(settings.chroma_path) / "manifest.json"
    previous = json.loads(path.read_text()) if path.exists() else {}
    if previous and previous["embedding_model"] != settings.embedding_model and not rebuild:
        raise RetrievalError("Embedding model changed; pass --rebuild.")
    if rebuild and COLLECTION in [c.name for c in db.list_collections()]:
        db.delete_collection(COLLECTION)
    collection = db.get_or_create_collection(
        COLLECTION,
        metadata={"hnsw:space": "cosine"},
        embedding_function=None,
    )
    existing = set(collection.get()["ids"])
    wanted = {n.id_ for n in nodes}
    added = [n for n in nodes if n.id_ not in existing]
    if added:
        VectorStoreIndex(
            added,
            storage_context=StorageContext.from_defaults(
                vector_store=ChromaVectorStore(chroma_collection=collection),
            ),
            embed_model=embed_model if embed_model is not None else embedding(settings),
        )
    stale = existing - wanted
    if stale:
        collection.delete(ids=sorted(stale))
    manifest = {
        "fingerprint": fingerprint,
        "embedding_model": settings.embedding_model,
        "chunk_size": CHUNK_SIZE,
        "chunk_overlap": CHUNK_OVERLAP,
        "documents": len({n.metadata["document_id"] for n in nodes}),
        "chunks": len(nodes),
        "chunk_ids": sorted(wanted),
    }
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n")
    temporary.replace(path)
    return {**manifest, "added": len(added), "removed": len(stale)}


def main() -> None:
    """CLI entrypoint; only the optional first model download needs internet."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--download-model", action="store_true")
    args = parser.parse_args()
    settings = Settings()
    if args.download_model:
        settings.embedding_offline = False
    result = ingest(settings, rebuild=args.rebuild)
    print(json.dumps({key: value for key, value in result.items() if key != "chunk_ids"}, indent=2))


if __name__ == "__main__":
    main()
