"""Shared credential-free fixtures; real RAG tests use cached local CPU embeddings."""

from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from ai_support_agent.agent.graph import SupportAgent, checkpoint_serializer
from ai_support_agent.core.config import ROOT, Settings
from ai_support_agent.core.contracts import Source
from ai_support_agent.rag.corpus import load_nodes
from ai_support_agent.rag.ingest import ingest
from ai_support_agent.rag.store import KnowledgeBase
from ai_support_agent.tools.pricing import Pricing


class FixtureRetriever:
    def __init__(self, sources: list[Source]) -> None:
        self.sources = sources

    def search(self, query: str, top_k: int = 4) -> list[Source]:
        return self.sources[:top_k]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None, chroma_path=tmp_path / "chroma", memory_path=tmp_path / "memory.db"
    )


@pytest.fixture
def pricing() -> Pricing:
    return Pricing(ROOT / "data/pricing.json")


@pytest.fixture
def source() -> Source:
    node = next(
        n
        for n in load_nodes(ROOT / "data/knowledge_base")
        if n.metadata["document_id"] == "refunds"
    )
    return Source(
        **{
            k: node.metadata[k]
            for k in (
                "chunk_id",
                "document_id",
                "title",
                "section",
                "path",
            )
        },
        snippet=node.text,
        score=0.8,
    )


@pytest.fixture
def agent(settings, pricing, source) -> SupportAgent:
    return SupportAgent(
        settings,
        FixtureRetriever([source]),
        pricing,
        checkpointer=InMemorySaver(serde=checkpoint_serializer()),
    )


@pytest.fixture(scope="session")
def real_kb(tmp_path_factory):
    settings = Settings(_env_file=None, chroma_path=tmp_path_factory.mktemp("chroma"))
    result = ingest(settings)
    return settings, KnowledgeBase(settings), result
