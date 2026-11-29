"""Kural motoru: bilgi grafiğinden A/B/C senaryo iskeletleri ve yapısal öncelik.

Malzemeler yalnızca katalogdan gelir (kırmızı çizgi #3). Model bu iskeleti zenginleştirir, değiştirmez.
"""
from __future__ import annotations

from .knowledge import Knowledge
from .schemas import Damage, MaterialRef, ProjectInput, Scenario, ScenarioId, SiteContext, Step, StructuralPriority

SCENARIO_LABELS: dict[ScenarioId, str] = {
    "A": "Koruma ağırlıklı (minimum müdahale)",
    "B": "Yeni işlevle dengeli",
    "C": "Yapısal ihtiyacı öne çıkan",
}
NEW_USE_KEYWORDS = ("otel", "müze", "muze", "kütüphane", "kutuphane", "ofis", "restoran", "kafe", "okul", "kültür", "kultur", "sergi", "konaklama", "ticari")
_ORDER = {"low": 0, "medium": 1, "high": 2, "urgent": 3}


def active_damages(damages: list[Damage]) -> list[Damage]:
    return [d for d in damages if d.review.status != "rejected"]


def structural_priority(k: Knowledge, damages: list[Damage], ctx: SiteContext | None) -> StructuralPriority:
    level, reasons, ids = "low", [], []

    def bump(new: str, reason: str, did: str | None = None) -> None:
        nonlocal level
        if _ORDER[new] > _ORDER[level]:
            level = new
        reasons.append(reason)
        if did:
            ids.append(did)

    for d in active_damages(damages):
        sig = k.nodes.get(d.damage_type, {}).get("structural_signal", "low")
        if sig == "high":
            bump("urgent" if d.severity >= 4 else ("high" if d.severity >= 3 else "medium"), f"{d.label} (şiddet {d.severity})", d.id)
        elif sig == "medium" and d.severity >= 3:
            bump("medium", f"{d.label} (şiddet {d.severity})", d.id)
    if ctx and ctx.hazard.pga_dd2 is not None and ctx.hazard.pga_dd2 >= 0.3 and level == "medium":
        bump("high", f"Deprem tehlikesi yüksek (PGA DD-2 = {ctx.hazard.pga_dd2} g) ve yapısal belirti var")
    ref = ctx.hazard.reference if ctx and ctx.hazard.pga_dd2 is None else None
    if ref and ref.pga is not None and ref.pga >= 0.3 and level == "medium":
        bump("high", f"Bölgesel model ({ref.model}, resmî değil) PGA ≈ {ref.pga} g ve yapısal belirti var — AFAD değeriyle teyit edilmeli")
    if not reasons:
        reasons.append("Fotoğraflarda yapısal nitelikli belirti tespit edilmedi (bu bir güvenlik beyanı değildir).")
    return StructuralPriority(level=level, reasons=reasons, damage_ids=ids)


def _needs_new_use(project: ProjectInput) -> bool:
    t = (project.target_use or "").lower()
    cur = (project.current_use or "").lower()
    return bool(t) and t != cur and any(w in t for w in NEW_USE_KEYWORDS)


def plan_scenarios(k: Knowledge, project: ProjectInput, typology: str, damages: list[Damage], ctx: SiteContext, prio: StructuralPriority) -> list[Scenario]:
    dmg = active_damages(damages)
    typ = k.typologies[typology]
    scenarios: list[Scenario] = []
    for sid in ("A", "B", "C"):
        chosen: dict[str, set[str]] = {}  # intervention_id -> addressed damage ids
        paths: list[list[str]] = []

        def add(iid: str, did: str | None = None, path: list[str] | None = None) -> None:
            node = k.nodes[iid]
            if node.get("scenario_weight", {}).get(sid, 1) == 0:
                return
            chosen.setdefault(iid, set())
            if did:
                chosen[iid].add(did)
            if path:
                paths.append(path)
            for req in k.out(iid, "requires"):
                add(req)

        for iid in typ["mandatory_steps"]:
            add(iid)
        for d in dmg:
            causes = d.probable_causes or k.out(d.damage_type, "caused_by")
            for c in causes:
                for iid in k.out(c, "addressed_by"):
                    add(iid, d.id, [d.damage_type, c, iid])
            for iid in k.out(d.damage_type, "treated_by"):
                add(iid, d.id, [d.damage_type, iid])
        if prio.level in ("high", "urgent"):
            add("INT-MONITOR-CRACK", None)
        if prio.level == "urgent":
            add("INT-SHORING", None)
        if project.coastal or any(d.damage_type == "DMG-SALT" for d in dmg):
            add("INT-SACRIFICIAL", None)
        if "INT-REPLASTER" in chosen:
            add("INT-PROTECTIVE-FINISH")
        if _needs_new_use(project):
            add("INT-NEW-USE-SERVICES")
            add("INT-NEW-USE-INDEPENDENT")

        steps: list[Step] = []
        counters: dict[int, int] = {}
        for iid in sorted(chosen, key=lambda i: (k.nodes[i]["phase"], i)):
            node = k.nodes[iid]
            ph = node["phase"]
            counters[ph] = counters.get(ph, 0) + 1
            mats = [MaterialRef(id=m["id"], name=m["name_tr"]) for m in k.materials_for(iid, typology)]
            roles = node.get("requires_roles", [])
            steps.append(Step(
                id=f"{sid}-S{ph}.{counters[ph]}", phase=ph, intervention_id=iid, action=node["label"],
                addresses=sorted(chosen[iid]), materials=mats, roles=roles,
                reversible=node.get("reversible", True), needs_kurul=node.get("needs_kurul", False),
                needs_engineer="insaat_muhendisi" in roles or node.get("policy") == "R1",
                sources=k.sources_for(iid), origin="rule",
            ))
        for p in paths:
            for iid in p[-1:]:
                for m in k.materials_for(iid, typology)[:1]:
                    p.append(m["id"])
        scenarios.append(Scenario(id=sid, label=SCENARIO_LABELS[sid], steps=steps, graph_paths=paths))
    return scenarios
