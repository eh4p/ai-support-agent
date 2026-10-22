"""Validated configuration; constructing settings performs no network or disk writes."""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[5]


class Settings(BaseSettings):
    """Local-only defaults, safe to use before configuring credentials."""

    model_config = SettingsConfigDict(env_file=ROOT / "apps/api/.env", extra="ignore")
    ai_provider: Literal["mock", "openai", "deepseek"] = "mock"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-5.4-mini"
    deepseek_api_key: SecretStr = SecretStr("")
    deepseek_model: str = "deepseek-flash"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_offline: bool = True
    chroma_path: Path = Path(".runtime/chroma")
    memory_path: Path = Path(".runtime/conversations.sqlite")
    corpus_path: Path = Path("data/knowledge_base")
    pricing_path: Path = Path("data/pricing.json")
    max_tool_rounds: int = Field(default=2, ge=1, le=3)
    model_output_tokens: int = Field(default=1200, ge=256, le=4096)
    model_timeout_seconds: float = Field(default=25, gt=0, le=60)
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    def resolve(self, path: Path) -> Path:
        """Resolve runtime/data paths consistently from any working directory."""
        return path if path.is_absolute() else ROOT / path

    def live_api_key(self) -> SecretStr:
        """Use only the selected provider's local credential."""
        return self.deepseek_api_key if self.ai_provider == "deepseek" else self.openai_api_key

    def live_model(self) -> str:
        """Identify the selected model for evaluation metadata."""
        return self.deepseek_model if self.ai_provider == "deepseek" else self.openai_model
