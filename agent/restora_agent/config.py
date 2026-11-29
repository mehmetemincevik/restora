"""Ortam değişkenlerinden ayarlar. Anahtar yoksa openrouter modu açık hata verir (sessiz yedeğe düşmez)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_AGENT_DIR = Path(__file__).resolve().parents[1]


def _load_dotenv() -> None:
    env = _AGENT_DIR / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


@dataclass(frozen=True)
class Settings:
    llm_mode: str
    openrouter_api_key: str | None
    openrouter_base_url: str
    model_reasoning: str
    model_fast: str
    model_image: str | None
    segmentation_url: str | None
    climate_live: bool
    llm_critic: bool
    privacy_blur: bool
    checkpoint_db: Path | str | None
    agent_token: str
    data_dir: Path
    storage_dir: Path

    def require_key(self) -> str:
        if not self.openrouter_api_key:
            raise RuntimeError("LLM_MODE=openrouter ama OPENROUTER_API_KEY boş. agent/.env dosyasını kontrol et.")
        return self.openrouter_api_key


def _path(name: str, default: str) -> Path:
    p = Path(os.environ.get(name, default))
    return p if p.is_absolute() else (_AGENT_DIR / p).resolve()


@lru_cache
def get_settings() -> Settings:
    _load_dotenv()
    mode = os.environ.get("LLM_MODE", "mock").strip().lower()
    if mode not in {"mock", "openrouter"}:
        raise RuntimeError(f"Geçersiz LLM_MODE: {mode}")
    return Settings(
        llm_mode=mode,
        openrouter_api_key=os.environ.get("OPENROUTER_API_KEY") or None,
        openrouter_base_url=os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        model_reasoning=os.environ.get("MODEL_REASONING", "google/gemini-4-argon"),
        model_fast=os.environ.get("MODEL_FAST", "google/gemini-4-argon"),
        model_image=os.environ.get("MODEL_IMAGE") or None,
        segmentation_url=os.environ.get("SEGMENTATION_URL") or None,
        climate_live=os.environ.get("CLIMATE_LIVE", "true").lower() == "true",
        llm_critic=os.environ.get("LLM_CRITIC", "true").lower() == "true",
        privacy_blur=os.environ.get("PRIVACY_BLUR", "true").lower() == "true",
        agent_token=os.environ.get("AGENT_TOKEN", ""),
        checkpoint_db=("memory" if os.environ.get("CHECKPOINT_DB") == "memory" else (Path(os.environ["CHECKPOINT_DB"]) if os.environ.get("CHECKPOINT_DB") else None)),
        data_dir=_path("DATA_DIR", "../data"),
        storage_dir=_path("STORAGE_DIR", "../storage"),
    )
