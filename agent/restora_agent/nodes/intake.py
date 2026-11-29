"""Alım: dosya sınıflama ve DXF ayrıştırma."""
from __future__ import annotations

from pathlib import Path

from langchain_core.runnables import RunnableConfig

from ..config import get_settings
from ..dxf import summarize_dxf
from .common import State, dump, load, traced

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic"}


def resolve(path: str) -> str:
    p = Path(path)
    return str(p if p.is_absolute() else get_settings().storage_dir / p)


def classify(filename: str, mime: str | None) -> str:
    n = filename.lower()
    ext = Path(n).suffix
    if ext == ".dxf":
        return "drawing_dxf"
    if ext == ".pdf":
        return "drawing_pdf"
    if ext in IMAGE_EXT or (mime or "").startswith("image/"):
        if any(w in n for w in ("rolove", "rölöve", "cizim", "çizim", "plan", "cephe_cizim", "kesit")):
            return "drawing_image"
        if any(w in n for w in ("hasar", "damage", "detay", "detail", "catlak", "çatlak")):
            return "damage_photo"
        return "facade_photo"
    return "other"


@traced("intake")
def intake(state: State, config: RunnableConfig) -> dict:
    r = load(state)
    drawings = []
    for f in r.project.files:
        f.kind = f.kind or classify(f.filename, f.mime)  # type: ignore[assignment]
        if f.kind == "drawing_dxf":
            drawings.append(summarize_dxf(f.id, resolve(f.path)))
    r.drawings = drawings
    r.status = "running"
    return {"run": dump(r), "round": 0}
