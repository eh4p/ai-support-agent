"""Generate the sole pricing prose fixture from canonical JSON."""

from ai_support_agent.core.config import ROOT, Settings
from ai_support_agent.tools.pricing import Pricing

if __name__ == "__main__":
    settings = Settings()
    (ROOT / "data/knowledge_base/pricing.md").write_text(
        Pricing(settings.resolve(settings.pricing_path)).markdown()
    )
