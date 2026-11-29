"""Şablon, overlay, temsili görsel ve PDF."""
from __future__ import annotations

from pathlib import Path

from langchain_core.runnables import RunnableConfig

from ..config import get_settings
from ..feasibility import build_feasibility
from ..knowledge import get_knowledge
from ..llm import LLMClient
from ..overlay import draw_overlay
from ..pafta import render_pafta
from ..pdf import render_pdf
from ..schemas import Violation
from ..template import build_template
from .common import State, dump, load, run_id, traced
from .intake import resolve


def run_dir(rid: str) -> Path:
    return get_settings().storage_dir / "runs" / rid


@traced("template")
def template(state: State, config: RunnableConfig) -> dict:
    r = load(state)
    rid = run_id(config)
    k = get_knowledge()
    sc = next(s for s in r.scenarios if s.id == r.approval.scenario_selected)
    r.template = build_template(k, r.project, sc, r.structural_priority)
    typ = r.building_profile.typology if r.building_profile else "kagir_anitsal"
    r.template.feasibility = build_feasibility(k, r.project, typ, sc, r.damages, r.structural_priority)
    out = run_dir(rid)
    overlays: dict[str, Path] = {}
    for f in r.project.files:
        ds = [d for d in r.damages if d.file_id == f.id]
        if ds:
            overlays[f.id] = draw_overlay(resolve(f.path), ds, out / f"overlay_{f.id}.png")
    # Cephe fotoğrafı yoksa ilk hasar fotoğrafı kullanılır
    facade = next((f for f in r.project.files if f.kind == "facade_photo"), None) or next(
        (f for f in r.project.files if f.kind in ("damage_photo", "detail_photo")), None)
    if facade:
        try:
            img = LLMClient().representative_image(resolve(facade.path), sc.summary or sc.label, out / "representative.png")
            r.representative_image_path = str(img) if img else None
        except Exception as e:  # opsiyonel özellik; akışı durdurmaz
            r.template.compliance.open_warnings.append(Violation(code="TEMSILI_GORSEL", message=f"Temsili görsel üretilemedi: {e}", severity="warning"))
    r.pdf_path = str(render_pdf(r, out / "restora_sablon.pdf", overlays))
    try:  # müdahale paftası taslağı (A3); hata akışı durdurmaz
        pf = render_pafta(r, out / "restora_pafta.pdf", overlays)
        r.pafta_path = str(pf) if pf else None
    except Exception as e:
        r.template.compliance.open_warnings.append(Violation(code="PAFTA", message=f"Pafta üretilemedi: {e}", severity="warning"))
    r.status = "completed"
    return {"run": dump(r)}
