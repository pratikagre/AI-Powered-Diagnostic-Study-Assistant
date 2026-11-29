"""Configuration and path management for GapFinder AI."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

_default_storage = (
    "/tmp/gapfinder_storage"
    if os.getenv("VERCEL")
    else str(BASE_DIR / "storage")
)
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", _default_storage)).resolve()
UPLOADS_DIR = STORAGE_DIR / "uploads"
CHROMA_DIR = STORAGE_DIR / "chroma_db"
DB_PATH = STORAGE_DIR / "study_app.db"

for directory in (STORAGE_DIR, UPLOADS_DIR, CHROMA_DIR):
    directory.mkdir(parents=True, exist_ok=True)

APP_SECRET_KEY = os.getenv("APP_SECRET_KEY", "gapfinder-ai-hackathon-2026-dev-secret")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()


def get_active_llm_provider() -> dict[str, str]:
    """Return the active LLM provider configuration without exposing secrets."""
    gemini_key = os.getenv("GEMINI_API_KEY", GEMINI_API_KEY).strip()
    openai_key = os.getenv("OPENAI_API_KEY", OPENAI_API_KEY).strip()
    if gemini_key:
        return {"provider": "gemini", "model": GEMINI_MODEL, "mode": "llm"}
    if openai_key:
        return {"provider": "openai", "model": OPENAI_MODEL, "mode": "llm"}
    return {
        "provider": "grounded-local",
        "model": "deterministic-extractive-v1",
        "mode": "local",
    }
