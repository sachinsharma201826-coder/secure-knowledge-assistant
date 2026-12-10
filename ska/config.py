"""Central configuration, read from environment variables (prefix SKA_)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SKA_", env_file=ROOT / ".env", extra="ignore", protected_namespaces=()
    )

    docs_dir: Path = ROOT / "data" / "docs"
    keys_file: Path = ROOT / "config" / "api_keys.json"
    audit_log: Path = ROOT / "logs" / "audit.log"
    model_cache: Path = ROOT / "models"
    cache_dir: Path = ROOT / ".cache"

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    use_dense: bool = True
    use_reranker: bool = True

    # Chunking strategy for documents with ### subsections: "subsection" or "chapter".
    chunking: str = "subsection"

    # Retrieval
    top_k: int = 5
    candidate_k: int = 30
    rerank_pool: int = 20
    # Cross-encoder logit below which a chunk is considered irrelevant.
    relevance_threshold: float = 0.0
    # Rerank penalty for summary chapters (FAQ / appendices / glossary).
    summary_penalty: float = 3.0

    # LLM backend: "auto" | "claude" | "gemini" | "extractive".
    # auto -> Claude if ANTHROPIC_API_KEY is set, else Gemini if GEMINI_API_KEY is set, else offline.
    llm_mode: str = "auto"
    anthropic_model: str = "claude-opus-5-5"
    gemini_model: str = "gemini-3.8-flash"
    # Tried in order when a model's daily quota runs out (free-tier quotas are per model).
    gemini_fallback_models: str = "gemini-3.7-flash,gemini-3.6-flash,gemini-3.5-flash"

    # Provider keys use their standard names (no SKA_ prefix) and are also read from .env.
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    gemini_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY")
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
