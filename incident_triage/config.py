"""All settings come from environment variables (optionally loaded from a .env file)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RUNBOOK_DIR = ROOT / "runbooks"


def llm_provider() -> str:
    return os.getenv("LLM_PROVIDER", "mock").lower()


def llm_model() -> str:
    return os.getenv("LLM_MODEL", "claude-sonnet-5-5")


def scenario_id() -> str:
    return os.getenv("SCENARIO", "s05")


def alerts_file() -> Path:
    return Path(os.getenv("ALERTS_FILE", str(ROOT / "alerts" / "alerts.jsonl")))


def webhook_url() -> str | None:
    return os.getenv("ALERT_WEBHOOK_URL") or None
