"""Generate a static chart only from an actually executed evaluation report."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from ai_support_agent.core.config import ROOT


def plot(path: Path) -> None:
    report = json.loads(path.read_text())
    metrics = report["metrics"]
    names = [
        "hit_at_4",
        "reciprocal_rank",
        "tool_correct",
        "pricing_correct",
        "abstention_correct",
    ]
    labels = [
        "Retrieval Hit@4",
        "Retrieval MRR",
        "Mock tool selection",
        "Exact pricing",
        "Mock abstention",
    ]
    fig, axis = plt.subplots(figsize=(9, 4.4), layout="constrained")
    bars = axis.barh(
        labels[::-1], [metrics[n]["value"] for n in names][::-1], color="#376951"
    )
    axis.set_xlim(0, 1.16)
    axis.set_xlabel("Measured proportion (0–1)")
    axis.set_title(
        f"Fern · {report['samples']} offline cases\nMock behavior is not live LLM quality",
        loc="left",
    )
    for bar, name in zip(bars, names[::-1], strict=True):
        metric = metrics[name]
        axis.text(
            bar.get_width() + 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"{metric['value']:.3f} (n={metric['samples']})",
            va="center",
            fontsize=9,
        )
    axis.spines[["top", "right"]].set_visible(False)
    fig.savefig(path.parent / "metrics.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    plot(ROOT / "artifacts/offline/results.json")
