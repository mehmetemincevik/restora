"""Onay noktaları: LangGraph interrupt ile insan onayı bekler."""
from __future__ import annotations

from datetime import datetime, timezone

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from ..events import emit
from ..knowledge import get_knowledge
from ..planner import structural_priority
from ..schemas import Damage, DamageReview, Review, ScenarioSelection
from .common import State, dump, load, run_id


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def damage_review(state: State, config: RunnableConfig) -> dict:
    rid = run_id(config)
    payload = interrupt({"type": "damage_review"})
    rev = DamageReview.model_validate(payload)
    r = load(state)
    k = get_knowledge()
    by_id = {d.id: d for d in r.damages}
    for e in rev.edits:
        d = by_id.get(e.id)
        if not d:
            continue
        d.review = Review(status=e.status, by=rev.reviewer, at=_now(), note=e.note)
        if e.status == "edited":
            if e.damage_type and e.damage_type in k.nodes:
                d.damage_type, d.label = e.damage_type, k.label(e.damage_type)
            d.severity = e.severity or d.severity
            d.bbox = e.bbox or d.bbox
            d.origin = "user"
    for n in rev.added:
        if n.damage_type not in k.nodes:
            continue
        r.damages.append(Damage(id=f"D{len(r.damages) + 1}", damage_type=n.damage_type, label=k.label(n.damage_type), file_id=n.file_id, bbox=n.bbox,
                                severity=n.severity, location_text=n.location_text, confidence=1.0, origin="user",
                                review=Review(status="accepted", by=rev.reviewer, at=_now(), note=n.note)))
    for d in r.damages:
        if d.review.status == "pending":
            d.review = Review(status="accepted", by=rev.reviewer, at=_now(), note="Toplu onay")
    r.approval.damages_approved = True
    r.approval.damages_approved_by = rev.reviewer
    r.approval.damages_approved_at = _now()
    r.structural_priority = structural_priority(k, r.damages, r.site_context)
    emit(rid, "node_finished", "damage_review")
    return {"run": dump(r)}


def scenario_selection(state: State, config: RunnableConfig) -> dict:
    rid = run_id(config)
    payload = interrupt({"type": "scenario_selection"})
    sel = ScenarioSelection.model_validate(payload)
    r = load(state)
    r.approval.scenario_selected = sel.scenario_id
    r.approval.scenario_selected_by = sel.reviewer
    r.approval.scenario_selected_at = _now()
    r.approval.selection_note = sel.note
    emit(rid, "node_finished", "scenario_selection")
    return {"run": dump(r)}
