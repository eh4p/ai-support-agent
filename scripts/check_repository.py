"""Check source links, required artifacts, and secret-shaped values without printing them."""

import re

from ai_support_agent.core.config import ROOT


def check() -> None:
    """Validate only distributable source, never ignored runtime data or local credentials."""
    excluded = {
        ".git",
        ".tools",
        ".venv",
        "node_modules",
        ".next",
        ".runtime",
        ".cache",
        "__pycache__",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        ".codex",
        ".agents",
        ".aws",
        "test-results",
        "playwright-report",
    }
    errors: list[str] = []
    for path in ROOT.rglob("*"):
        relative = path.relative_to(ROOT)
        if not path.is_file() or any(p in excluded for p in relative.parts):
            continue
        if path.name.startswith(".env") and path.name != ".env.example":
            continue
        if path.suffix in {".png", ".jpg", ".gif"}:
            continue
        text = path.read_text(errors="replace")
        if re.search(r"sk-[A-Za-z0-9_-]{20,}", text):
            errors.append(f"Secret-shaped token detected in {relative}")
        if path.suffix == ".md":
            for link in re.findall(r"\]\(([^)]+)\)", text):
                if "://" in link or link.startswith("#"):
                    continue
                target = link.split("#")[0]
                if target and not (path.parent / target).exists():
                    errors.append(f"Broken relative link in {relative}: {target}")
    for name in (
        "README.md",
        "LICENSE",
        "apps/api/uv.lock",
        "apps/web/package-lock.json",
        ".github/workflows/ci.yml",
        "data/evaluation/cases.json",
    ):
        if not (ROOT / name).is_file():
            errors.append(f"Missing {name}")
    if errors:
        raise SystemExit("\n".join(errors))
    print("Source links, required files, and secret-shaped token checks passed.")


if __name__ == "__main__":
    check()
