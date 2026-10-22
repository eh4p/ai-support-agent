"""Contracts shared by the Python layers and mirrored in the HTTP client."""

from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator

ToolName = Literal["search_knowledge_base", "calculate_subscription_price"]


class Source(BaseModel):
    """A citation assembled from real retrieved node metadata."""

    chunk_id: str
    document_id: str
    title: str
    section: str
    path: str
    snippet: str = Field(max_length=1400)
    score: float | None = None


class Retriever(Protocol):
    """Injectable retrieval boundary with bounded structured evidence."""

    def search(self, query: str, top_k: int = 4) -> list[Source]: ...


class ToolAction(BaseModel):
    """Internal action evidence used by tests/evaluation, never chain-of-thought."""

    name: ToolName
    arguments: dict[str, Any]
    ok: bool = True


class ChatRequest(BaseModel):
    """One bounded turn and an optional opaque conversation identifier."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"message": "If I upgrade to Pro for three months, how much will it cost?"},
                {
                    "message": "What will it cost for three months?",
                    "thread_id": "demo-conversation",
                },
            ]
        },
    )
    message: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,64}$")

    @field_validator("message")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message must contain text")
        return value.strip()


class ChatResponse(BaseModel):
    """Stable UI-facing response; all policies in the content are fictional."""

    thread_id: str
    answer: str
    sources: list[Source]
    tools_used: list[ToolName]
    provider: Literal["mock", "openai", "deepseek"]
    abstained: bool


class Draft(BaseModel):
    """Model synthesis constrained to citation IDs validated by the graph."""

    answer: str = Field(min_length=1, max_length=6000)
    source_ids: list[str] = Field(default_factory=list, max_length=12)
    abstained: bool = False
