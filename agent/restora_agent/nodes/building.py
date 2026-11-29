"""Yapı analizi."""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig

from ..llm import ImageIn, LLMClient
from .common import State, dump, load, traced
from .intake import resolve


def photo_inputs(r) -> list[ImageIn]:  # noqa: ANN001
    return [ImageIn(file_id=f.id, path=resolve(f.path)) for f in r.project.files if f.kind in ("facade_photo", "damage_photo", "detail_photo", "drawing_image")]


@traced("building")
def building(state: State, config: RunnableConfig) -> dict:
    r = load(state)
    prof = LLMClient().analyze_building(r.project, photo_inputs(r), r.drawings)
    if r.project.typology_hint and prof.typology != r.project.typology_hint:
        prof.notes.append(f"Model '{prof.typology}' önerdi; kullanıcı ipucu '{r.project.typology_hint}' esas alındı.")
        prof.typology = r.project.typology_hint
    r.building_profile = prof
    return {"run": dump(r)}
