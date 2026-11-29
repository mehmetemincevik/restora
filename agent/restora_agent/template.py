"""Seçilen senaryodan restorasyon şablonu (Template) üretir."""
from __future__ import annotations

from .knowledge import Knowledge
from .schemas import ComplianceSummary, NewNeed, PhaseBlock, ProjectInput, Scenario, StructuralPriority, Template

_NEW_NEEDS = [
    (("otel", "konaklama"), NewNeed(need="Konaklama işlevi", approach="Islak hacimler özgün dokudan bağımsız, sökülebilir modüllerle; tesisat yüzeyden ve geri alınabilir.",
                                     checks=["Yangın güvenliği için eşdeğer çözüm (uzman)", "Erişilebilirlik", "Islak hacim nem yönetimi"])),
    (("müze", "muze", "sergi", "kültür", "kultur"), NewNeed(need="Sergi/kültür işlevi", approach="Bağımsız sergileme sistemleri; iklim kontrolü özgün dokuya minimum bağlantıyla.",
                                                         checks=["Ziyaretçi yükü ve kaçış yolları (uzman)", "Erişilebilirlik", "Aydınlatmanın özgün yüzeylere etkisi"])),
    (("kütüphane", "kutuphane", "okul"), NewNeed(need="Kütüphane/eğitim işlevi", approach="Raf ve mobilya yükleri bağımsız sistemlerle; döşeme yükü mühendisle değerlendirilir.",
                                                checks=["Döşeme yük değişimi (mühendis)", "Erişilebilirlik", "Yangın güvenliği (uzman)"])),
    (("restoran", "kafe", "ticari", "ofis"), NewNeed(need="Ticari/ofis işlevi", approach="Mutfak ve tesisat bağımsız modüllerde; havalandırma çıkışları özgün cepheden değil.",
                                                     checks=["Yangın güvenliği (uzman)", "Havalandırma ve koku", "Erişilebilirlik"])),
]


def new_needs(project: ProjectInput) -> list[NewNeed]:
    t = (project.target_use or "").lower()
    out = [nn for keys, nn in _NEW_NEEDS if any(k in t for k in keys)]
    if t:
        out.append(NewNeed(need="Enerji ve konfor", approach="Yalıtım ve iklimlendirme buhar geçirgenliği korunarak; iç yüzde kapiler aktif çözümler değerlendirilir.",
                           checks=["Yoğuşma riski (uzman)", "Süslemeli yüzeylerde uygulanmaz"]))
    return out


def build_template(k: Knowledge, project: ProjectInput, sc: Scenario, prio: StructuralPriority) -> Template:
    phases = []
    for ph in sorted({s.phase for s in sc.steps}):
        phases.append(PhaseBlock(order=ph, name=k.phases.get(ph, f"Aşama {ph}"), steps=[s for s in sc.steps if s.phase == ph]))
    irrev = [s.action for s in sc.steps if not s.reversible]
    sources = sorted({src for s in sc.steps for src in s.sources})
    errors = [v for v in sc.violations if v.severity == "error"]
    comp = ComplianceSummary(
        minimum_intervention="Uygun" if sc.id == "A" or len(sc.steps) <= 18 else "Gözden geçir: adım sayısı yüksek",
        reversibility="Uygun" if not irrev else "Geri alınamaz adımlar: " + "; ".join(irrev),
        compatibility="Uygun: yalnızca katalog malzemeleri, yasak malzeme yok" if not any(v.code == "YASAK_MALZEME" for v in errors) else "İHLAL: yasak malzeme",
        distinguishability="Tamamlama ve değişimlerde ayırt edilebilirlik ve belgeleme şartı adımlara eklendi",
        r1_structural_policy=f"Yapısal öncelik: {prio.level}. Güvenlik beyanı ve hesap üretilmedi; inşaat mühendisi değerlendirmesi zorunlu adım.",
        open_warnings=sc.violations,
    )
    return Template(scenario_id=sc.id, phases=phases, new_needs=new_needs(project), compliance=comp, structural_priority=prio, sources=sources)
