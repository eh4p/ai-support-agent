"""Measured offline retrieval/demo evaluation and explicitly opted-in paid live evaluation."""

import argparse
import csv
import json
import platform
import shutil
import time
from pathlib import Path
from statistics import mean
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, Field

from ai_support_agent.agent.graph import SupportAgent, checkpoint_serializer
from ai_support_agent.core.config import ROOT, Settings
from ai_support_agent.core.contracts import Retriever, ToolName
from ai_support_agent.rag.ingest import ingest
from ai_support_agent.rag.store import KnowledgeBase
from ai_support_agent.tools.pricing import Pricing


class Case(BaseModel):
    """Hand-authored labels and assertion checks, never model-generated gold answers."""

    id: str
    category: str
    question: str
    gold_docs: list[str] = Field(default_factory=list)
    expected_tools: list[ToolName]
    assertions: list[str] = Field(default_factory=list)
    expect_abstain: bool = False
    expected_price: dict[str, Any] | None = None
    total: str | None = None
    previous_turns: list[str] = Field(default_factory=list)
    fixture: str | None = None
    rubric: str


def percentile(values: list[float], quantile: float) -> float:
    """Linearly interpolated sample percentile (including single-sample runs)."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def evaluate(cases: list[Case], settings: Settings, retrievers: dict[str, Retriever]) -> dict:
    """Separate actual retrieval scores from mock behavior and limited answer assertions."""
    pricing = Pricing(settings.resolve(settings.pricing_path))
    rows: list[dict[str, Any]] = []
    for case in cases:
        retriever = retrievers[case.fixture or "main"]
        raw = retriever.search(case.question, 4) if case.gold_docs else []
        ranks = [i + 1 for i, s in enumerate(raw) if s.document_id in case.gold_docs]
        agent = SupportAgent(
            settings, retriever, pricing, checkpointer=InMemorySaver(serde=checkpoint_serializer())
        )
        thread = "evaluation-" + case.id
        prior_usage: dict[str, int] = {}
        for question in case.previous_turns:
            _, prior_state = agent.run(question, thread)
            for key, value in prior_state["usage"].items():
                prior_usage[key] = prior_usage.get(key, 0) + value
        start = time.perf_counter()
        response, state = agent.run(case.question, thread)
        latency = (time.perf_counter() - start) * 1000
        observed_args = [
            a.arguments for a in state["actions"] if a.name == "calculate_subscription_price"
        ]
        args_correct = case.expected_price is None or case.expected_price in observed_args
        tool_ok = set(response.tools_used) == set(case.expected_tools) and args_correct
        actual_prices = [p.total for p in state["prices"]]
        rows.append(
            {
                "id": case.id,
                "category": case.category,
                "question": case.question,
                "retrieved_documents": [s.document_id for s in raw],
                "hit_at_4": bool(ranks) if case.gold_docs else None,
                "all_gold_at_4": set(case.gold_docs) <= {s.document_id for s in raw}
                if case.gold_docs
                else None,
                "reciprocal_rank": 1 / min(ranks) if ranks else 0 if case.gold_docs else None,
                "tool_correct": tool_ok,
                "observed_actions": [a.model_dump() for a in state["actions"]],
                "pricing_correct": case.total in actual_prices if case.total is not None else None,
                "assertions_pass": all(
                    a.lower() in response.answer.lower() for a in case.assertions
                ),
                "abstention_correct": response.abstained == case.expect_abstain,
                "expected_abstention": case.expect_abstain,
                "citation_provenance": {s.chunk_id for s in response.sources}
                <= {s.chunk_id for s in state["sources"]},
                "latency_ms": latency,
                "answer": response.answer,
                "cited_ids": [s.chunk_id for s in response.sources],
                "usage": {
                    key: state["usage"].get(key, 0) + prior_usage.get(key, 0)
                    for key in set(state["usage"]) | set(prior_usage)
                },
                "rubric": case.rubric,
            }
        )

    def score(key: str) -> dict[str, float | int]:
        values = [r[key] for r in rows if r[key] is not None]
        return {"value": mean(values) if values else 0, "samples": len(values)}

    usage = {
        key: sum(r["usage"].get(key, 0) for r in rows)
        for key in ("requests", "input_tokens", "output_tokens", "cached_tokens")
    }
    return {
        "tier": "offline-mock" if settings.ai_provider == "mock" else "live",
        "samples": len(rows),
        "top_k": 4,
        "metrics": {
            key: score(key)
            for key in (
                "hit_at_4",
                "all_gold_at_4",
                "reciprocal_rank",
                "tool_correct",
                "pricing_correct",
                "assertions_pass",
                "abstention_correct",
                "citation_provenance",
            )
        },
        "abstention_on_unsupported": {
            "value": mean(r["abstention_correct"] for r in rows if r["expected_abstention"]),
            "samples": sum(r["expected_abstention"] for r in rows),
        },
        "latency_ms": {
            "p50": percentile([r["latency_ms"] for r in rows], 0.5),
            "p95": percentile([r["latency_ms"] for r in rows], 0.95),
        },
        "usage": usage,
        "estimated_cost_usd": 0 if settings.ai_provider == "mock" else None,
        "live_answer_quality": "not run / requires a live provider API key"
        if settings.ai_provider == "mock"
        else "Assertion rubric only; human faithfulness review required",
        "limitations": "Mock scores measure rules and integration, not LLM reasoning. "
        "Substring assertions are not a semantic faithfulness judge. "
        "Retrieval labels use document IDs. Latency excludes model/index loading and "
        "preliminary retrieval; includes graph, tools, synthesis.",
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "embedding_model": settings.embedding_model,
            "embedding_device": "cpu",
            "provider": settings.ai_provider,
            "llm": settings.live_model() if settings.ai_provider != "mock" else None,
        },
        "rows": rows,
    }


def fixture_indexes(settings: Settings) -> dict[str, Retriever]:
    """Index hostile/conflicting documents separately, never contaminate the product corpus."""
    result: dict[str, Retriever] = {"main": KnowledgeBase(settings)}
    for name, files in {
        "injection": ["injection.md"],
        "conflict": ["conflict-a.md", "conflict-b.md"],
    }.items():
        corpus = ROOT / ".runtime/evaluation" / name / "corpus"
        corpus.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "data/knowledge_base/pricing.md", corpus / "pricing.md")
        for file in files:
            shutil.copyfile(ROOT / "data/evaluation/adversarial" / file, corpus / file)
        config = settings.model_copy(
            update={
                "corpus_path": corpus,
                "chroma_path": corpus.parent / "chroma",
            }
        )
        ingest(config)
        result[name] = KnowledgeBase(config)
    return result


def save(report: dict, output: Path) -> None:
    """Persist machine-readable observations and compact CSV for plotting/review."""
    output.mkdir(parents=True, exist_ok=True)
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    fields = [
        "id",
        "category",
        "hit_at_4",
        "reciprocal_rank",
        "tool_correct",
        "pricing_correct",
        "assertions_pass",
        "abstention_correct",
        "latency_ms",
    ]
    with (output / "cases.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: row[k] for k in fields} for row in report["rows"])


def main() -> None:
    """Offline by default; paid calls require both --live and --allow-paid."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--provider", choices=["deepseek", "openai"], default="deepseek")
    parser.add_argument("--allow-paid", action="store_true")
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.live and not args.allow_paid:
        parser.error(
            "Live evaluation can spend credits; add --allow-paid only after the final key step."
        )
    if not 1 <= args.limit <= 60:
        parser.error("Limit must be 1–60")
    settings = Settings()
    settings.ai_provider = args.provider if args.live else "mock"
    if args.live and not settings.live_api_key().get_secret_value():
        key_name = "DEEPSEEK_API_KEY" if args.provider == "deepseek" else "OPENAI_API_KEY"
        parser.error(f"Live evaluation needs the final local {key_name} setup step.")
    cases = [
        Case.model_validate(case)
        for case in json.loads((ROOT / "data/evaluation/cases.json").read_text())
    ][: args.limit]
    start = time.perf_counter()
    retrievers = fixture_indexes(settings)
    report = evaluate(cases, settings, retrievers)
    report["total_runtime_seconds"] = time.perf_counter() - start
    # Dated public pricing assumption, applied only to recorded tokens for this exact model.
    if args.live and settings.ai_provider == "openai" and settings.openai_model == "gpt-5.4-mini":
        usage = report["usage"]
        report["pricing_assumptions"] = {
            "as_of": "2026-10-14",
            "input_per_million": 0.75,
            "cached_input_per_million": 0.075,
            "output_per_million": 4.5,
            "source": "https://developers.openai.com/api/docs/models/gpt-5.4-mini",
        }
        report["estimated_cost_usd"] = (
            (usage["input_tokens"] - usage["cached_tokens"]) * 0.75
            + usage["cached_tokens"] * 0.075
            + usage["output_tokens"] * 4.5
        ) / 1_000_000
    if (
        args.live
        and settings.ai_provider == "deepseek"
        and settings.deepseek_model == "deepseek-flash"
    ):
        usage = report["usage"]
        report["pricing_assumptions"] = {
            "as_of": "2026-10-14",
            "input_per_million": {"off_peak": 0.15, "peak": 0.30},
            "cached_input_per_million": {"off_peak": 0.003, "peak": 0.006},
            "output_per_million": {"off_peak": 0.60, "peak": 1.20},
            "source": "https://api-docs.deepseek.com/quick_start/pricing/",
            "note": "Bounds assume all measured requests used one rate window; "
            "actual billing depends on time and cache usage.",
        }
        off_peak = (
            (usage["input_tokens"] - usage["cached_tokens"]) * 0.15
            + usage["cached_tokens"] * 0.003
            + usage["output_tokens"] * 0.60
        ) / 1_000_000
        report["estimated_cost_range_usd"] = {"off_peak": off_peak, "peak": off_peak * 2}
        # Do not report an exact cost without identifying each request's billing window.
    output = args.output or ROOT / "artifacts" / ("live" if args.live else "offline")
    save(report, output)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
