"""Reusable local embeddings and metadata-rich LlamaIndex/Chroma retrieval."""

import json
import os

import chromadb
from chromadb.config import Settings as ChromaSettings
from huggingface_hub.constants import HF_HUB_CACHE
from llama_index.core import VectorStoreIndex
from llama_index.core.schema import MetadataMode
from llama_index.core.vector_stores import MetadataFilter, MetadataFilters
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore

from ai_support_agent.core.config import Settings
from ai_support_agent.core.contracts import Source
from ai_support_agent.core.errors import ConfigurationError, RetrievalError

COLLECTION = "fern_knowledge"


def embedding(settings: Settings) -> HuggingFaceEmbedding:
    """Load MiniLM on CPU, optionally refusing all model-download network access."""
    os.environ["HF_HUB_OFFLINE"] = "1" if settings.embedding_offline else "0"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    try:
        return HuggingFaceEmbedding(
            model_name=settings.embedding_model,
            device="cpu",
            trust_remote_code=False,
            local_files_only=settings.embedding_offline,
            cache_folder=HF_HUB_CACHE,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        raise ConfigurationError(
            "Local embedding model unavailable. Run support-ingest --download-model once online."
        ) from exc


def client(settings: Settings) -> chromadb.ClientAPI:
    """Open one persistent Chroma client with anonymous product telemetry disabled."""
    return chromadb.PersistentClient(
        path=str(settings.resolve(settings.chroma_path)),
        settings=ChromaSettings(anonymized_telemetry=False),
    )


class KnowledgeBase:
    """A single model/index instance reused across requests; never re-ingests."""

    def __init__(self, settings: Settings) -> None:
        path = settings.resolve(settings.chroma_path)
        manifest = path / "manifest.json"
        if not manifest.exists():
            raise RetrievalError("Knowledge index is missing. Run support-ingest before chat.")
        metadata = json.loads(manifest.read_text())
        if metadata["embedding_model"] != settings.embedding_model:
            raise RetrievalError(
                "Embedding model changed; rebuild the index with support-ingest --rebuild."
            )
        self.db = client(settings)
        self.collection = self.db.get_collection(COLLECTION)
        if not self.collection.count():
            raise RetrievalError("Knowledge index is empty. Run support-ingest --rebuild.")
        self.index = VectorStoreIndex.from_vector_store(
            ChromaVectorStore(chroma_collection=self.collection),
            embed_model=embedding(settings),
        )

    def search(self, query: str, top_k: int = 4) -> list[Source]:
        """Retrieve current documents only; scores are similarities, not confidence."""
        if not query.strip() or len(query) > 2000 or not 1 <= top_k <= 6:
            raise ValueError("Search needs 1–2000 characters and top_k between 1 and 6")
        retriever = self.index.as_retriever(
            similarity_top_k=top_k,
            filters=MetadataFilters(filters=[MetadataFilter(key="status", value="current")]),
        )
        hits = retriever.retrieve(query)
        return [
            Source(
                chunk_id=hit.node.node_id,
                document_id=hit.node.metadata["document_id"],
                title=hit.node.metadata["title"],
                section=hit.node.metadata["section"],
                path=hit.node.metadata["path"],
                snippet=hit.node.get_content(metadata_mode=MetadataMode.NONE)[:1400],
                score=hit.score,
            )
            for hit in hits
        ]
