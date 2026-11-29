"""Müdahale senaryoları: bilgi grafiğinden iskelet, modelle zenginleştirme."""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig

from .. import humanize
from ..knowledge import get_knowledge
from ..llm import LLMClient
from ..planner import plan_scenarios
from ..schemas import Suggestion
from .common import State, dump, load, traced


@traced("intervention")
def intervention(state: State, config: RunnableConfig) -> dict:
    r = load(state)
    k = get_knowledge()
    rnd = state.get("round", 0)
    typ = r.building_profile.typology if r.building_profile else "kagir_anitsal"
    prev = {s.id: s.violations for s in r.scenarios}
    skeletons = plan_scenarios(k, r.project, typ, r.damages, r.site_context, r.structural_priority)
    llm = LLMClient()
    catalog = [m for m in k.materials.values() if typ in m["typologies"]]
    enriched = []
    for sc in skeletons:
        sc.violations = prev.get(sc.id, [])  # önceki turun ihlalleri modele bağlam olarak gider
        e = llm.enrich_scenario(sc, r.building_profile, r.site_context, r.project, catalog, rnd)
        sc.summary = e.summary
        tech = e.technique_map()
        for st in sc.steps:
            if st.id in tech:
                st.technique = tech[st.id]
        sc.suggestions = [Suggestion(text=s.text, material_text=s.material_text) for s in e.suggestions]
        sc.violations = []
        enriched.append(sc)
    r.scenarios = [humanize.scenario(k, sc) for sc in enriched]
    return {"run": dump(r), "round": rnd}
