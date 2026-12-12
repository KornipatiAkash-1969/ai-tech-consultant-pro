from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")


@dataclass
class Settings:
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "").strip()
    claude_primary_model: str = os.getenv("CLAUDE_PRIMARY_MODEL", "claude-sonnet-4-20250514")
    claude_fast_model: str = os.getenv("CLAUDE_FAST_MODEL", "claude-3-5-haiku-20241022")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    task3_port: int = int(os.getenv("TASK3_PORT", "8003"))
    task1_base_url: str = os.getenv("TASK1_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
    kb_api_token: str = os.getenv("KB_API_TOKEN", "dev-internal-token")
    scope_db_path: str = os.getenv(
        "SCOPE_DB_PATH",
        "/tmp/meeting_scope.db"
        if os.getenv("VERCEL")
        else str(Path(__file__).resolve().parents[1] / "data" / "meeting_scope.db"),
    )
    default_hourly_rate: float = float(os.getenv("DEFAULT_HOURLY_RATE", "125.0"))
    default_currency: str = os.getenv("DEFAULT_CURRENCY", "USD")
    default_tax_rate: float = float(os.getenv("DEFAULT_TAX_RATE", "0.0"))

    @property
    def has_anthropic_key(self) -> bool:
        return bool(self.anthropic_api_key)

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def active_llm_mode(self) -> str:
        if self.has_anthropic_key:
            return "anthropic"
        if self.has_gemini_key:
            return "gemini_fallback"
        return "local_fallback"


settings = Settings()
