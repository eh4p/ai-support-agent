"""Real corpus, stable metadata, idempotence, current-policy filtering, and failures."""

import pytest
from llama_index.core.embeddings import MockEmbedding

from ai_support_agent.core.errors import ConfigurationError, RetrievalError
from ai_support_agent.rag.corpus import load_nodes
from ai_support_agent.rag.ingest import ingest
from ai_support_agent.rag.store import KnowledgeBase, embedding


@pytest.mark.real_rag
def test_ingestion_metadata_and_idempotence(real_kb):
    settings, kb, first = real_kb
    second = ingest(settings)
    assert first["documents"] == 12
    assert first["added"] == first["chunks"]
    assert second["added"] == second["removed"] == 0
    assert first["fingerprint"] == second["fingerprint"]
    assert kb.collection.count() == first["chunks"]


@pytest.mark.real_rag
@pytest.mark.parametrize(
    "query,document",
    [
        ("refund first subscription 14 days", "refunds"),
        ("Basic and Pro storage limits", "limits"),
        ("CSV task import columns", "integrations"),
        ("invitation link expired", "troubleshooting"),
    ],
)
def test_similarity_retrieval(real_kb, query, document):
    _, kb, result = real_kb
    sources = kb.search(query, 4)
    assert document in {s.document_id for s in sources}
    assert "refunds-archive" not in {s.document_id for s in sources}
    assert all(s.chunk_id in result["chunk_ids"] and s.title and s.section for s in sources)


def test_empty_corpus(tmp_path):
    with pytest.raises(RetrievalError, match="empty"):
        load_nodes(tmp_path)


def test_malformed_document(tmp_path):
    (tmp_path / "invalid.md").write_text("No title or metadata")
    with pytest.raises(RetrievalError, match="Malformed"):
        load_nodes(tmp_path)


def test_missing_index(settings):
    with pytest.raises(RetrievalError, match="missing"):
        KnowledgeBase(settings)


def test_embedding_model_unavailable(settings):
    settings.embedding_model = "missing/nonexistent-model-for-test"
    with pytest.raises(ConfigurationError, match="unavailable"):
        embedding(settings)


def test_changed_documents_remove_stale(settings, tmp_path, pricing):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "pricing.md").write_text(pricing.markdown())
    (corpus / "policy.md").write_text(
        "# Policy\nFictional demo documentation. Version: 2026-10-14.\n"
        "Status: current\n## Policy\nOriginal policy content.\n"
    )
    settings.corpus_path = corpus
    first = ingest(settings, embed_model=MockEmbedding(embed_dim=384))
    (corpus / "policy.md").write_text(
        "# Policy\nFictional demo documentation. Version: 2026-10-14.\n"
        "Status: current\n## Policy\nUpdated policy content.\n"
    )
    changed = ingest(settings, embed_model=MockEmbedding(embed_dim=384))
    assert changed["added"] == changed["removed"] == 1
    assert first["chunks"] == changed["chunks"]


def test_pricing_mismatch_rejected(settings, tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "pricing.md").write_text(
        "# Pricing\nFictional demo documentation. Version: 2026-10-14.\n## Price\nPro costs zero."
    )
    settings.corpus_path = corpus
    with pytest.raises(RetrievalError, match="Pricing prose"):
        ingest(settings)
