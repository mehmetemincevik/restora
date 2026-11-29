"""Uyum kontrolü (eleştirmen): kural kontrolleri ve model eleştirisi. İhlal varsa en çok 2 tur yeniden planlanır."""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig

from ..config import get_settings
from .. import humanize
from ..critic import check
from ..events import emit
from ..knowledge import get_knowledge
from ..llm import LLMClient
from .common import State, dump, load, run_id, traced

MAX_ROUNDS = 2


@traced("compliance")
def compliance(state: State, config: RunnableConfig) -> dict:
    r = load(state)
    k = get_knowledge()
    llm = LLMClient()
    typ = r.building_profile.typology if r.building_profile else "kagir_anitsal"
    checked = []
    for sc in r.scenarios:
        sc2, viol = check(k, r.project, typ, sc, r.structural_priority)
        # LLM_CRITIC=false ise yalnız kural tabanlı eleştirmen çalışır; kırmızı çizgiler zaten kural tarafında
        extra = llm.critic(sc2, r.building_profile, r.project) if get_settings().llm_critic else []
        sc2.violations = [humanize.violation(k, v) for v in viol + extra]  # kimlik yerine okunur ad
        for v in sc2.violations:
            if v.severity == "error":
                emit(run_id(config), "violation", "compliance", f"Senaryo {sc.id} — {v.title}: {v.message}")
        checked.append(sc2)
    r.scenarios = checked
    r.critic_rounds = state.get("round", 0) + 1
    return {"run": dump(r), "round": state.get("round", 0) + 1}


def route_after_compliance(state: State) -> str:
    r = load(state)
    has_error = any(v.severity == "error" for sc in r.scenarios for v in sc.violations)
    return "intervention" if has_error and state.get("round", 0) < MAX_ROUNDS else "scenario_selection"
