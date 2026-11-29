"""Hasar tespiti: varsa segmentasyon servisi, ardından modelle etiketleme."""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig

from ..knowledge import get_knowledge
from ..llm import ImageIn, LLMClient
from ..schemas import Damage
from ..segmentation import segment
from .common import State, dump, load, traced
from .intake import resolve


@traced("damage")
def damage(state: State, config: RunnableConfig) -> dict:
    r = load(state)
    k = get_knowledge()
    typ = r.building_profile.typology if r.building_profile else "kagir_anitsal"
    allowed = k.damage_types(typ)
    allowed_ids = {a["id"] for a in allowed}
    causes = [n for n in k.nodes.values() if n["type"] == "cause"]
    cause_ids = {c["id"] for c in causes}
    llm = LLMClient()
    photos = [f for f in r.project.files if f.kind in ("facade_photo", "damage_photo", "detail_photo")]
    out: list[Damage] = []
    for idx, f in enumerate(photos):
        path = resolve(f.path)
        drafts = llm.detect_damages(ImageIn(file_id=f.id, path=path), idx, typ, allowed, causes, segment(path))
        for d in drafts:
            if d.damage_type not in allowed_ids:
                continue  # listede olmayan tür: modelin uydurması, alınmaz
            out.append(Damage(
                id=f"D{len(out) + 1}", damage_type=d.damage_type, label=k.label(d.damage_type), file_id=f.id, bbox=d.bbox,
                severity=d.severity, location_text=d.location_text, probable_causes=[c for c in d.probable_causes if c in cause_ids],
                confidence=d.confidence, origin="model",
            ))
    r.damages = out
    return {"run": dump(r)}
