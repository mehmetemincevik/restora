"""Çalıştırma olayları (SSE için).

Olaylar bellekte tutulur ve her çalıştırma için `storage/runs/<run_id>/events.jsonl` dosyasına satır satır eklenir.
Agent yeniden başlarsa ilk erişimde dosyadan geri yüklenir; sıra numarası (seq) kaldığı yerden devam eder, böylece mobil
`?after=` ile kaldığı yerden okumaya devam edebilir. Dosyaya yazılamazsa akış durmaz (yalnız bellek içi kalır).
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)
_lock = threading.Lock()
_events: dict[str, list[dict]] = {}
_SAFE = re.compile(r"^[\w-]{1,80}$")

NODE_TITLES = {
    "intake": "Dosyalar alınıyor", "building": "Yapı analizi", "damage": "Hasar tespiti", "context": "Saha bağlamı",
    "damage_review": "Onay 1: hasar listesi", "intervention": "Müdahale senaryoları", "compliance": "Uyum kontrolü (eleştirmen)",
    "scenario_selection": "Onay 2: senaryo seçimi", "template": "Şablon ve PDF",
}


def _file(run_id: str) -> Path | None:
    if not _SAFE.match(run_id):  # yol enjeksiyonuna karşı (run_id URL'den gelir)
        return None
    from .config import get_settings  # noqa: PLC0415 — döngüsel içe aktarmayı önlemek için geç

    return Path(get_settings().storage_dir) / "runs" / run_id / "events.jsonl"


def _load(run_id: str, create: bool = True) -> list[dict]:
    """Kilit altında çağrılır. Bellekte yoksa dosyadan yükler. `create=False`: bilinmeyen kimlik önbelleğe alınmaz."""
    evs = _events.get(run_id)
    if evs is not None:
        return evs
    evs = []
    f = _file(run_id)
    if f and f.exists():
        try:
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    evs.append(json.loads(line))
        except (OSError, ValueError) as e:  # yarım yazılmış son satır vb.
            log.warning("olay dosyası okunamadı (%s): %s", run_id, e)
    if evs or create:
        _events[run_id] = evs
    return evs


def emit(run_id: str, type_: str, node: str | None = None, message: str | None = None, **data: object) -> None:
    with _lock:
        evs = _load(run_id)
        ev = {"seq": len(evs), "ts": time.time(), "type": type_, "node": node,
              "title": NODE_TITLES.get(node or "", node), "message": message, "data": data}
        evs.append(ev)
        f = _file(run_id)
        if f:
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                with f.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(ev, ensure_ascii=False, default=str) + "\n")
            except OSError as e:
                log.warning("olay dosyaya yazılamadı (%s): %s", run_id, e)


def since(run_id: str, seq: int) -> list[dict]:
    with _lock:
        return list(_load(run_id, create=False)[max(seq, 0):])


def _forget(run_id: str | None = None) -> None:
    """Testler için: bellek önbelleğini boşaltır (yeniden başlatmayı taklit eder)."""
    with _lock:
        if run_id is None:
            _events.clear()
        else:
            _events.pop(run_id, None)
