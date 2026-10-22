"""Currency-safe arithmetic against the single authoritative pricing fixture."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PriceArgs(BaseModel):
    """Whole monthly seat subscriptions; no tax, proration, or discounts."""

    model_config = ConfigDict(extra="forbid")
    plan: Literal["basic", "pro"]
    months: int = Field(ge=1, le=36, strict=True)
    seats: int = Field(default=1, ge=1, le=100, strict=True)


class PriceResult(BaseModel):
    """Structured deterministic quote with an explicit assumption boundary."""

    plan: str
    months: int
    seats: int
    currency: str
    unit_monthly: str
    monthly_total: str
    total: str
    assumptions: str
    pricing_version: str


class Pricing:
    """Load canonical prices once; calculate using Decimal without model involvement."""

    def __init__(self, path: Path) -> None:
        self.data = json.loads(path.read_text())
        if self.data["currency"] != "USD" or set(self.data["plans"]) != {"basic", "pro"}:
            raise ValueError("Pricing must define USD Basic and Pro")
        for plan in self.data["plans"].values():
            if type(plan["monthly_cents"]) is not int or plan["monthly_cents"] <= 0:
                raise ValueError("Prices must be positive integer cents")

    def calculate(self, args: PriceArgs) -> PriceResult:
        """Return exact amounts for validated whole-month, per-seat subscriptions."""
        unit = Decimal(self.data["plans"][args.plan]["monthly_cents"]) / 100
        monthly = unit * args.seats
        return PriceResult(
            plan=args.plan,
            months=args.months,
            seats=args.seats,
            currency="USD",
            unit_monthly=f"{unit:.2f}",
            monthly_total=f"{monthly:.2f}",
            total=f"{monthly * args.months:.2f}",
            assumptions="Whole months; per seat; before tax; no discounts or proration.",
            pricing_version=self.data["version"],
        )

    def markdown(self) -> str:
        """Generate price prose rather than maintaining a second price source."""
        lines = [
            "# Fern plan pricing",
            "",
            "Fictional demo documentation. Version: 2026-10-14.",
            "Status: current",
            "",
            "## Monthly prices",
            "",
        ]
        for key, plan in self.data["plans"].items():
            amount = Decimal(plan["monthly_cents"]) / 100
            lines.append(f"{key.title()} costs USD {amount:.2f} per seat per month.")
        lines.extend(
            [
                "",
                "Prices exclude tax. There are no annual or multi-month discounts.",
                "Subscriptions use whole months. Mid-cycle proration is not documented.",
                "A quote supports 1–36 months and 1–100 seats. Limits apply per workspace.",
                "",
                "## Quote examples",
                "",
                "Ask the calculation tool for totals; this page defines only unit prices.",
                "",
            ]
        )
        return "\n".join(lines)
