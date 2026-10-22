"""Reference arithmetic, argument validation, and generated prose consistency."""

import json

import pytest
from pydantic import ValidationError

from ai_support_agent.core.config import ROOT
from ai_support_agent.tools.pricing import PriceArgs, Pricing


@pytest.mark.parametrize(
    "plan,months,seats,total",
    [
        ("basic", 1, 1, "12.00"),
        ("pro", 3, 1, "87.00"),
        ("pro", 3, 5, "435.00"),
        ("basic", 36, 100, "43200.00"),
        ("pro", 36, 100, "104400.00"),
    ],
)
def test_reference_quotes(pricing, plan, months, seats, total):
    result = pricing.calculate(PriceArgs(plan=plan, months=months, seats=seats))
    assert result.total == total
    assert result.currency == "USD"
    assert "before tax" in result.assumptions


@pytest.mark.parametrize(
    "field,value",
    [
        ("months", 0),
        ("months", -1),
        ("months", 37),
        ("months", 1.5),
        ("months", True),
        ("months", "3"),
        ("seats", 0),
        ("seats", 101),
        ("seats", 1.5),
        ("plan", "enterprise"),
    ],
)
def test_invalid_arguments(field, value):
    args = {"plan": "pro", "months": 3, "seats": 1, field: value}
    with pytest.raises(ValidationError):
        PriceArgs.model_validate(args)


def test_prose_is_generated(pricing):
    assert (ROOT / "data/knowledge_base/pricing.md").read_text() == pricing.markdown()


def test_currency_guard(tmp_path):
    data = json.loads((ROOT / "data/pricing.json").read_text())
    data["currency"] = "EUR"
    path = tmp_path / "price.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="USD"):
        Pricing(path)
