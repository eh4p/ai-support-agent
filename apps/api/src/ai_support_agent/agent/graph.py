"""An explicit bounded LangGraph with durable, thread-scoped local memory."""

import sqlite3
from threading import RLock
from typing import Any, TypedDict, cast
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from ai_support_agent.agent.prompts import ABSTENTION, DECISION
from ai_support_agent.agent.providers import (
    DeepSeekProvider,
    MockProvider,
    OpenAIProvider,
    Provider,
    reject_hosted_tracing,
)
from ai_support_agent.core.config import Settings
from ai_support_agent.core.contracts import ChatResponse, Retriever, Source, ToolAction, ToolName
from ai_support_agent.core.errors import ModelError, SupportError
from ai_support_agent.tools.definitions import create_tools
from ai_support_agent.tools.pricing import PriceResult, Pricing


class State(TypedDict, total=False):
    """Per-turn evidence resets while the bounded conversation history persists."""

    question: str
    history: list[dict[str, str]]
    working: list[BaseMessage]
    calls: list[dict[str, Any]]
    rounds: int
    sources: list[Source]
    prices: list[PriceResult]
    actions: list[ToolAction]
    errors: list[str]
    answer: str
    cited: list[Source]
    abstained: bool
    usage: dict[str, int]


def checkpoint_serializer() -> JsonPlusSerializer:
    """Allow only owned structured state types; never enable arbitrary pickle fallback."""
    return JsonPlusSerializer(
        allowed_msgpack_modules=[
            ("ai_support_agent.core.contracts", "Source"),
            ("ai_support_agent.core.contracts", "ToolAction"),
            ("ai_support_agent.tools.pricing", "PriceResult"),
        ]
    )


def add_usage(current: dict[str, int], message: AIMessage | None) -> dict[str, int]:
    """Accumulate actual SDK usage only; mock invocations count as zero OpenAI requests."""
    if message is None or message.usage_metadata is None:
        return current
    usage = message.usage_metadata
    return {
        "requests": current.get("requests", 0) + 1,
        "input_tokens": current.get("input_tokens", 0) + usage["input_tokens"],
        "output_tokens": current.get("output_tokens", 0) + usage["output_tokens"],
        "cached_tokens": current.get("cached_tokens", 0)
        + usage.get("input_token_details", {}).get("cache_read", 0),
    }


class SupportAgent:
    """Thin application owner for two tools, a checkpointer, and the compiled graph."""

    def __init__(
        self,
        settings: Settings,
        retriever: Retriever,
        pricing: Pricing,
        provider: Provider | None = None,
        checkpointer: BaseCheckpointSaver | None = None,
    ) -> None:
        reject_hosted_tracing()
        self.settings = settings
        self.provider = provider or (
            MockProvider()
            if settings.ai_provider == "mock"
            else DeepSeekProvider(settings)
            if settings.ai_provider == "deepseek"
            else OpenAIProvider(settings)
        )
        self.tools = create_tools(retriever, pricing)
        self._connection: sqlite3.Connection | None = None
        self.lock = RLock()
        if checkpointer is None:
            path = settings.resolve(settings.memory_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            self._connection = sqlite3.connect(path, check_same_thread=False)
            checkpointer = SqliteSaver(self._connection, serde=checkpoint_serializer())
        graph = StateGraph(State)
        graph.add_node("model_decision", self.decide)
        graph.add_node("tool_execution", self.execute)
        graph.add_node("response_synthesis", self.synthesize)
        graph.add_edge(START, "model_decision")
        graph.add_conditional_edges(
            "model_decision",
            self.route,
            {
                "tools": "tool_execution",
                "answer": "response_synthesis",
            },
        )
        graph.add_edge("tool_execution", "model_decision")
        graph.add_edge("response_synthesis", END)
        self.graph = graph.compile(checkpointer=checkpointer)

    def decide(self, state: State) -> dict[str, Any]:
        """Decide from history and receipts, never from untrusted retrieved passages."""
        if state["rounds"] >= self.settings.max_tool_rounds:
            return {"calls": []}
        history: list[BaseMessage] = []
        for turn in state.get("history", []):
            history.extend([HumanMessage(turn["question"]), AIMessage(turn["answer"])])
        messages = [SystemMessage(DECISION), *history, *state["working"]]
        result = self.provider.decide(messages, list(self.tools.values()))
        if len(result.tool_calls) > 2:
            raise ModelError("Model exceeded the two-call tool budget; please retry.")
        return {
            "calls": result.tool_calls,
            "working": [*state["working"], result],
            "usage": add_usage(state["usage"], result),
        }

    def route(self, state: State) -> str:
        """Enforce a finite graph loop even when a model repeatedly asks for tools."""
        return "tools" if state["calls"] else "answer"

    def execute(self, state: State) -> dict[str, Any]:
        """Validate via LangChain schemas, retain evidence, and emit only safe receipts."""
        sources = {s.chunk_id: s for s in state["sources"]}
        prices, errors, actions = (
            list(state["prices"]),
            list(state["errors"]),
            list(state["actions"]),
        )
        working = list(state["working"])
        for call in state["calls"]:
            name, args = call["name"], call["args"]
            receipt = "Tool failed."
            if name not in self.tools:
                errors.append("Unknown tool request rejected")
            else:
                action = ToolAction(name=name, arguments=args)
                actions.append(action)
                try:
                    result = self.tools[name].invoke(args)
                    if name == "search_knowledge_base":
                        for value in result:
                            source = Source.model_validate(value)
                            sources[source.chunk_id] = source
                        receipt = (
                            f"Search completed; {len(result)} evidence chunks stored for synthesis."
                        )
                    else:
                        price = PriceResult.model_validate(result)
                        prices.append(price)
                        receipt = (
                            "Canonical quote calculated and stored for deterministic rendering."
                        )
                except ValidationError:
                    action.ok = False
                    errors.append("Use Basic or Pro, integer months 1–36, and integer seats 1–100.")
                except (SupportError, ValueError) as exc:
                    action.ok = False
                    errors.append(str(exc))
            working.append(ToolMessage(content=receipt, tool_call_id=call["id"]))
        return {
            "sources": list(sources.values())[:12],
            "prices": prices,
            "errors": errors,
            "actions": actions,
            "working": working,
            "rounds": state["rounds"] + 1,
        }

    def synthesize(self, state: State) -> dict[str, Any]:
        """Validate citation provenance and append exact, independently computed totals."""
        draft, raw = self.provider.synthesize(
            state["question"],
            state.get("history", []),
            state["sources"],
            state["prices"],
            state["errors"],
        )
        available = {s.chunk_id: s for s in state["sources"]}
        invalid = set(draft.source_ids) - available.keys()
        uncited = not draft.abstained and not draft.source_ids and not state["prices"]
        # Greetings are allowed; factual answers without current evidence fail closed.
        greeting = state["question"].lower().strip(" !.") in {"hi", "hello", "thanks", "thank you"}
        if invalid or (uncited and not greeting):
            draft.answer, draft.source_ids, draft.abstained = ABSTENTION, [], True
        if draft.abstained:
            draft.source_ids = []
        answer = draft.answer
        for price in state["prices"]:
            answer += (
                f"\n\n{price.plan.title()}: USD {price.unit_monthly} × {price.seats} seat(s) "
                f"× {price.months} month(s) = USD {price.total}. {price.assumptions}"
            )
        history = [
            *state.get("history", []),
            {"question": state["question"], "answer": answer[:1200]},
        ][-8:]
        while sum(len(t["question"]) + len(t["answer"]) for t in history) > 12000:
            history.pop(0)
        return {
            "answer": answer,
            "cited": [available[key] for key in dict.fromkeys(draft.source_ids)],
            "abstained": draft.abstained,
            "history": history,
            "usage": add_usage(state["usage"], raw),
        }

    def run(self, message: str, thread_id: str | None = None) -> tuple[ChatResponse, State]:
        """Serialize local invocations to avoid concurrent writes to a single conversation."""
        thread_id = thread_id or uuid4().hex
        initial: State = {
            "question": message,
            "working": [HumanMessage(message)],
            "calls": [],
            "rounds": 0,
            "sources": [],
            "prices": [],
            "actions": [],
            "errors": [],
            "usage": {},
        }
        with self.lock:
            result = self.graph.invoke(
                initial,
                {
                    "configurable": {"thread_id": thread_id},
                    "recursion_limit": 12,
                },
            )
        names: list[ToolName] = list(dict.fromkeys(a.name for a in result["actions"]))
        response = ChatResponse(
            thread_id=thread_id,
            answer=result["answer"],
            sources=result["cited"],
            tools_used=names,
            provider=self.settings.ai_provider,
            abstained=result["abstained"],
        )
        return response, cast(State, result)

    def close(self) -> None:
        """Release the local memory database at application shutdown."""
        if self._connection is not None:
            self._connection.close()
