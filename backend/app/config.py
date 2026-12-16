import hashlib
import json
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "warden.yaml"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore", env_ignore_empty=True)

    database_url: str = "postgresql+psycopg://warden:warden@localhost:5432/warden"
    worker_model: str = "fake:scripted"
    warden_model: str = "fake:scripted"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    openai_base_url: str = "https://opencode.ai/inference/go/openai/v1"
    openai_api_key: str = ""
    opencode_bin: str = "opencode"
    opencode_timeout: int = 150  # seconds for one reply
    whowhen_dir: str = "~/agent-watchdog/data/whowhen/Hand-Crafted"
    free_models_only: bool = True
    fake_delay: float = 0.0  # seconds per simulated call, so a demo can be watched
    llm_concurrency: int = 5
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"
    run_token_budget_default: int = 60_000
    run_max_steps: int = 60
    # No default on purpose: paid calls must refuse to start until someone sets a cap.
    daily_spend_cap_usd: float | None = None
    warden_enabled_default: bool = True
    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def settings() -> Settings:
    return Settings()


@lru_cache
def file_config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text())


def run_config(task_id: str, warden_enabled: bool, overrides: dict[str, Any]) -> dict[str, Any]:
    """Everything that determines how a run behaves. Never holds secrets."""
    s = settings()
    return {
        "task_id": task_id,
        "warden_enabled": warden_enabled,
        "models": {"worker": s.worker_model, "warden": s.warden_model, "embedding": s.embedding_model},
        "budgets": {"tokens": s.run_token_budget_default, "max_steps": s.run_max_steps},
        **file_config(),
        "overrides": overrides,
        "opencode_version": opencode_version(),
    }


@lru_cache
def opencode_version() -> str | None:
    """OpenCode adds its own text to every call, so runs made with different versions do not compare."""
    try:
        r = subprocess.run([settings().opencode_bin, "--version"], capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() or None


def config_hash(config: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:16]
