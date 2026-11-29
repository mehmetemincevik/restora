"""Opsiyonel segmentasyon servisi istemcisi.

Beklenen sözleşme: POST {SEGMENTATION_URL} multipart 'file' → JSON
{"regions": [{"bbox": [x, y, w, h] (0–1), "label": "crack|damp|loss|...", "mask_ref": "opsiyonel"}]}
URL tanımlı değilse boş liste döner; hasar düğümü modelin kutu koordinatlarını kullanır.
"""
from __future__ import annotations

import logging

import httpx

from .config import get_settings

log = logging.getLogger(__name__)


def segment(path: str) -> list[dict]:
    url = get_settings().segmentation_url
    if not url:
        return []
    try:
        with open(path, "rb") as f:
            r = httpx.post(url, files={"file": f}, timeout=60)
        r.raise_for_status()
        return list(r.json().get("regions", []))
    except Exception as e:
        log.warning("Segmentasyon servisi hatası: %s", e)
        return []
