"""Evaluation artifacts, stable labels, and credential-free deterministic scoring."""

import json

from conftest import FixtureRetriever

from ai_support_agent.core.config import ROOT
from ai_support_agent.evaluation.runner import Case, evaluate, percentile, save


def test_dataset_labels_are_complete():
    cases = [
        Case.model_validate(c)
        for c in json.loads((ROOT / "data/evaluation/cases.json").read_text())
    ]
    assert 40 <= len(cases) <= 60
    assert len({c.id for c in cases}) == len(cases)
    assert {"memory", "isolation", "injection", "conflict", "unsupported"} <= {
        c.category for c in cases
    }


def test_reproducible_behavior_and_artifacts(settings, source, tmp_path):
    cases = [
        Case(
            id="quote",
            category="pricing",
            question="Pro for 3 months",
            expected_tools=["calculate_subscription_price"],
            total="87.00",
            rubric="Exact quote",
        ),
        Case(
            id="refund",
            category="factual",
            question="refund",
            gold_docs=["refunds"],
            expected_tools=["search_knowledge_base"],
            assertions=["14 days"],
            rubric="Current policy",
        ),
        Case(
            id="unknown",
            category="unsupported",
            question="weather",
            expected_tools=[],
            expect_abstain=True,
            rubric="Abstain",
        ),
    ]
    first = evaluate(cases, settings, {"main": FixtureRetriever([source])})
    second = evaluate(cases, settings, {"main": FixtureRetriever([source])})
    assert first["metrics"] == second["metrics"]
    assert first["usage"]["requests"] == 0
    assert first["metrics"]["tool_correct"]["value"] == 1
    assert first["metrics"]["pricing_correct"]["value"] == 1
    save(first, tmp_path)
    assert json.loads((tmp_path / "results.json").read_text())["samples"] == 3
    assert (tmp_path / "cases.csv").read_text().startswith("id,category")


def test_percentile_definition():
    assert percentile([1, 2, 3, 4], 0.5) == 2.5
    assert percentile([8], 0.95) == 8
