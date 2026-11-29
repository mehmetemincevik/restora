"""DXF rölöve ayrıştırma: katmanlar, sınırlar, birim, varlık sayıları, yazılar."""
from __future__ import annotations

from collections import Counter

import ezdxf
from ezdxf import bbox

from .schemas import DrawingSummary

_UNITS = {0: None, 1: "inç", 2: "feet", 4: "mm", 5: "cm", 6: "m"}


def summarize_dxf(file_id: str, path: str) -> DrawingSummary:
    notes: list[str] = []
    try:
        doc = ezdxf.readfile(path)
    except (OSError, ezdxf.DXFStructureError) as e:
        return DrawingSummary(file_id=file_id, notes=[f"DXF okunamadı: {e}"])
    msp = doc.modelspace()
    counts = Counter(e.dxftype() for e in msp)
    texts: list[str] = []
    for e in msp.query("TEXT MTEXT"):
        t = e.plain_text() if e.dxftype() == "MTEXT" else e.dxf.text
        if t and t.strip():
            texts.append(t.strip())
        if len(texts) >= 50:
            break
    ext = None
    try:
        box = bbox.extents(msp)
        if box.has_data:
            ext = (round(box.size.x, 3), round(box.size.y, 3))
    except Exception as e:  # ezdxf bazı varlıklarda hesaplayamayabilir
        notes.append(f"Sınırlar hesaplanamadı: {e}")
    units = _UNITS.get(doc.header.get("$INSUNITS", 0))
    if units is None:
        notes.append("Çizim birimi tanımsız; ölçüler göreli kabul edilmeli.")
    return DrawingSummary(
        file_id=file_id,
        layers=sorted(layer.dxf.name for layer in doc.layers),
        extents_m=ext,
        units=units,
        entity_counts=dict(counts),
        texts=texts,
        notes=notes,
    )
