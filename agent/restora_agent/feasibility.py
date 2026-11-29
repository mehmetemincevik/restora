"""Ön fizibilite göstergeleri.

Kapsam sınıfı, seçilen senaryonun adımlarından ŞEFFAF bir puanlamayla çıkar; para ve süre bandı yalnızca
data/rules/feasibility_bands.json uzman tarafından doldurulduysa verilir. Değer uydurulmaz.
"""
from __future__ import annotations

from .knowledge import Knowledge
from .schemas import Damage, Feasibility, ProjectInput, Scenario, StructuralPriority

ROLE_TR = {
    "mimar": "Restorasyon mimarı", "insaat_muhendisi": "İnşaat mühendisi", "konservator": "Konservatör", "laboratuvar": "Laboratuvar",
    "usta_tas": "Taş ustası", "usta_siva": "Sıva/harç ustası", "usta_ahsap": "Ahşap ustası", "usta_cati": "Çatı ustası",
}

# Süreç kapıları: sıralı ve genel; süre içermez. Dayanak: 2863 md. 9, Yapı Esasları Yönetmeliği md. 4 ve 9, ICOMOS 2003 3.19–3.22.
_GATES = [
    "Rölöve, restitüsyon ve restorasyon projelerinin hazırlanması (yetkili müellif)",
    "Koruma bölge kurulu onayı (esaslı onarım ve inşai/fiziki müdahale için)",
    "Uygulama ve kontrollük",
    "İzleme ve bakım planı",
]


def scope_points(sc: Scenario, damages: list[Damage], prio: StructuralPriority) -> tuple[int, list[str]]:
    pts, why = 0, []
    n = len(sc.steps)
    if n >= 15:
        pts, why = pts + 2, why + [f"{n} iş kalemi (≥15: +2)"]
    elif n >= 9:
        pts, why = pts + 1, why + [f"{n} iş kalemi (9–14: +1)"]
    active = [d for d in damages if d.review.status != "rejected"]
    mx = max((d.severity for d in active), default=0)
    if mx >= 4:
        pts, why = pts + 2, why + ["en yüksek hasar şiddeti 4/4 (+2)"]
    elif mx == 3:
        pts, why = pts + 1, why + ["en yüksek hasar şiddeti 3/4 (+1)"]
    if prio.level == "urgent":
        pts, why = pts + 2, why + ["yapısal öncelik ACİL (+2)"]
    elif prio.level == "high":
        pts, why = pts + 1, why + ["yapısal öncelik yüksek (+1)"]
    irrev = sum(1 for s in sc.steps if not s.reversible)
    if irrev:
        pts, why = pts + 1, why + [f"{irrev} geri alınamaz adım (+1)"]
    return pts, why or ["sınırlı iş kalemi ve düşük şiddet"]


def _band(k: Knowledge, typology: str, scope: str) -> dict | None:
    return next((b for b in k.feasibility_bands if b.get("typology") == typology and b.get("scope") == scope), None)


def _pair(v: object) -> tuple[float, float] | None:
    if isinstance(v, (list, tuple)) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v) and 0 <= v[0] <= v[1]:
        return float(v[0]), float(v[1])
    return None


def build_feasibility(k: Knowledge, project: ProjectInput, typology: str, sc: Scenario, damages: list[Damage], prio: StructuralPriority) -> Feasibility:
    pts, why = scope_points(sc, damages, prio)
    scope = "dar" if pts <= 1 else "orta" if pts <= 3 else "genis"
    roles = sorted({r for s in sc.steps for r in s.roles}, key=lambda r: list(ROLE_TR).index(r) if r in ROLE_TR else 99)
    band = _band(k, typology, scope) or {}
    per_m2 = _pair(band.get("cost_try_per_m2"))
    dur = _pair(band.get("duration_months"))
    area = project.floor_area_m2
    total = (round(per_m2[0] * area), round(per_m2[1] * area)) if per_m2 and area else None
    gates = list(_GATES)
    if any(s.needs_engineer for s in sc.steps):
        gates.insert(1, "İnşaat mühendisi değerlendirmesi ve gerekirse sağlamlaştırma projesi (R1)")
    return Feasibility(
        scope_class=scope, scope_points=pts, scope_reasons=why,
        step_count=len(sc.steps), phase_count=len({s.phase for s in sc.steps}),
        disciplines=[ROLE_TR.get(r, r) for r in roles],
        kurul_steps=sum(1 for s in sc.steps if s.needs_kurul), engineer_steps=sum(1 for s in sc.steps if s.needs_engineer),
        irreversible_steps=sum(1 for s in sc.steps if not s.reversible), lab_required="laboratuvar" in roles,
        process_gates=gates, floor_area_m2=area, cost_try_per_m2=per_m2, cost_try_total=total, duration_months=dur,
        band_source=(f"{band.get('source')} ({band.get('retrieved_on') or 'tarih yok'})" if band.get("source") else None),
    )
