"""Eleştirmen: deterministik ilke ve kırmızı çizgi kontrolleri (R1, katalog, yasak malzeme, kaynak).

Model tabanlı eleştiri (llm.critic) bunun üstüne eklenir; bu dosya her modda çalışır.
"""
from __future__ import annotations

import re
import unicodedata

from .knowledge import Knowledge
from .schemas import ProjectInput, Scenario, StructuralPriority, Suggestion, Violation

FORBIDDEN_TERMS: dict[str, list[str]] = {
    "FORBID-CEMENT-MORTAR": ["cimento", "portland", "beton harc"],
    "FORBID-ACRYLIC-PAINT": ["akrilik", "plastik boya"],
    "FORBID-SANDBLAST": ["kumlama", "asitle", "asit ile"],
    "FORBID-EPOXY-STRUCTURAL": ["epoksi"],
}
REMOVAL_WORDS = ("sok", "kaldir", "arindir", "temizlen", "uzaklastir", "yerine")
SAFETY_PATTERNS = [
    r"\bguvenli(dir)?\b", r"guclendirme gerekmez", r"guclendirmeye gerek yok", r"risk yok(tur)?",
    r"\d+(\.\d+)?\s*(kn|mpa|kpa|ton/m)", r"tasima kapasitesi",
]


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower().replace("ı", "i"))
    return "".join(c for c in t if not unicodedata.combining(c))


def forbidden_hit(text: str) -> str | None:
    n = norm(text)
    for fid, terms in FORBIDDEN_TERMS.items():
        if any(t in n for t in terms):
            return fid
    return None


def map_suggestion(k: Knowledge, s: Suggestion, typology: str) -> Suggestion:
    """Serbest metin öneriyi kataloğa eşle veya reddet (kırmızı çizgi #3–4)."""
    text = s.material_text or s.text
    fid = forbidden_hit(text)
    if fid:
        return s.model_copy(update={"accepted": False, "reason": f"Yasak malzeme: {k.forbidden[fid]['name_tr']} — {k.forbidden[fid]['reason']}"})
    if not s.material_text:
        return s.model_copy(update={"accepted": True, "reason": "Malzeme içermeyen öneri"})
    words = {w for w in re.findall(r"\w+", norm(s.material_text)) if len(w) > 3}
    best, score = None, 0
    for m in k.materials.values():
        if typology not in m["typologies"]:
            continue
        mw = {w for w in re.findall(r"\w+", norm(m["name_tr"])) if len(w) > 3}
        sc = len(words & mw)
        if sc > score:
            best, score = m, sc
    if best and score >= 2:
        return s.model_copy(update={"accepted": True, "mapped_material_id": best["id"], "reason": f"Kataloğa eşlendi: {best['name_tr']}"})
    return s.model_copy(update={"accepted": False, "reason": "Katalogda karşılığı yok; önerilemez (katalog dışı malzeme)."})


def check(k: Knowledge, project: ProjectInput, typology: str, sc: Scenario, prio: StructuralPriority) -> tuple[Scenario, list[Violation]]:
    v: list[Violation] = []
    typ = k.typologies[typology]
    iids = {s.intervention_id for s in sc.steps}

    # 1. zorunlu adımlar
    for req in typ["mandatory_steps"]:
        if req not in iids:
            v.append(Violation(code="ZORUNLU_ADIM_EKSIK", message=f"Zorunlu adım eksik: {k.label(req)}"))
    # 2. katalog ve yasak malzeme (adımlar)
    for st in sc.steps:
        for m in st.materials:
            if m.id not in k.materials:
                v.append(Violation(code="KATALOG_DISI", message=f"Katalog dışı malzeme: {m.name}", step_id=st.id))
        for txt in [st.action, st.technique or ""] + [m.name for m in st.materials]:
            fid = forbidden_hit(txt)
            if fid and txt in (st.action, st.technique) and any(w in norm(txt) for w in REMOVAL_WORDS):
                continue  # yasak malzemenin SÖKÜLMESİ ihlal değildir
            if fid:
                v.append(Violation(code="YASAK_MALZEME", message=f"{k.forbidden[fid]['name_tr']} içeriyor", step_id=st.id))
        if not st.sources:
            v.append(Violation(code="KAYNAKSIZ", message=f"Adımın kaynağı yok: {st.action}", severity="warning", step_id=st.id))
        for src in st.sources:
            if src not in k.sources:
                v.append(Violation(code="BILINMEYEN_KAYNAK", message=f"Bilinmeyen kaynak kimliği: {src}", step_id=st.id))
    # 3. R1: güvenlik beyanı / hesap ifadesi
    texts = [sc.summary or ""] + [s.technique or "" for s in sc.steps] + [s.text for s in sc.suggestions]
    for t in texts:
        n = norm(t)
        if any(re.search(p, n) for p in SAFETY_PATTERNS):
            v.append(Violation(code="R1_GUVENLIK_BEYANI", message=f"Yapısal güvenlik beyanı/hesap ifadesi yasak: \"{t[:80]}\""))
    if prio.level in ("high", "urgent") and "INT-ENGINEER" not in iids:
        v.append(Violation(code="R1_MUHENDIS_YOK", message="Yapısal öncelik yüksek ama mühendis değerlendirmesi adımı yok"))
    # 4. öneriler: kataloğa eşleme
    mapped = [map_suggestion(k, s, typology) for s in sc.suggestions]
    for s in mapped:
        if not s.accepted and s.reason and s.reason.startswith("Yasak"):
            v.append(Violation(code="YASAK_MALZEME", message=f"Model önerisi reddedildi: \"{s.material_text or s.text}\" — {s.reason}"))
        elif not s.accepted:
            v.append(Violation(code="KATALOG_DISI", message=f"Model önerisi kataloğa eşlenemedi: \"{s.material_text}\"", severity="warning"))
    # 5. kurul ve tescil grubu
    grp = (project.registration.group or "").upper().strip()
    for st in sc.steps:
        if grp == "I" and st.intervention_id in ("INT-NEW-USE-INDEPENDENT", "INT-REMOVE-ADDITION"):
            v.append(Violation(code="GRUP_I_DIKKAT", message=f"I. grup yapıda '{st.action}' kurulda ayrıca gerekçelendirilmeli", severity="warning", step_id=st.id))
    # 6. senaryo A minimum müdahale
    if sc.id == "A":
        irrev = [s for s in sc.steps if not s.reversible and s.intervention_id != "INT-REMOVE-CEMENT"]
        for s in irrev:
            v.append(Violation(code="MINIMUM_MUDAHALE", message=f"Koruma ağırlıklı senaryoda geri alınamaz adım: {s.action}", severity="warning", step_id=s.id))

    score = 1.0 - 0.15 * sum(1 for x in v if x.severity == "error") - 0.03 * sum(1 for x in v if x.severity == "warning")
    score -= 0.02 * sum(1 for s in sc.steps if not s.reversible)
    return sc.model_copy(update={"suggestions": mapped, "violations": v, "principle_score": round(max(0.0, min(1.0, score)), 2)}), v
