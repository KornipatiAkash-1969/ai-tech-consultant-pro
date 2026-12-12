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
    task1_port: int = int(os.getenv("TASK1_PORT", "8001"))
    kb_api_token: str = os.getenv("KB_API_TOKEN", "dev-internal-token")
    kb_sitemap_url: str = os.getenv(
        "KB_SITEMAP_URL",
        "https://support.brilliantdirectories.com/support/sitemap.xml",
    )
    kb_crawl_delay_seconds: float = float(os.getenv("KB_CRAWL_DELAY_SECONDS", "0.35"))
    kb_max_concurrent_requests: int = int(os.getenv("KB_MAX_CONCURRENT_REQUESTS", "3"))
    kb_db_path: str = os.getenv(
        "KB_DB_PATH",
        "/tmp/knowledge_brain.db"
        if os.getenv("VERCEL")
        else str(Path(__file__).resolve().parents[1] / "data" / "knowledge_brain.db"),
    )
    seed_assets_dir: str = str(
        Path(__file__).resolve().parents[1] / "data" / "seed_corpus"
    )
    abstain_threshold: float = float(os.getenv("KB_ABSTAIN_THRESHOLD", "0.28"))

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
