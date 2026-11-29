"""RunResult'tan PDF restorasyon şablonu üretir. Onay tamamlanmadıysa TASLAK filigranı basılır."""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image as RLImage
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .feasibility import ROLE_TR
from .knowledge import get_knowledge
from .schemas import RunResult

STONE, TERRA, SAND, SAND2, GREEN, GREY = (colors.HexColor(c) for c in ("#3E3A36", "#A4502F", "#F3ECE2", "#E6D9C6", "#2F6B4F", "#7A736B"))
# (normal, kalın) yazı tipi çiftleri: Linux DejaVu, Windows Arial, macOS Arial
_FONTS = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("/usr/share/fonts/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
]
PRIORITY_TR = {"low": "Düşük", "medium": "Orta", "high": "Yüksek", "urgent": "ACİL"}


def _fonts() -> tuple[str, str]:
    for reg, bold in _FONTS:
        if Path(reg).exists() and Path(bold).exists():
            if "R" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("R", reg))
                pdfmetrics.registerFont(TTFont("RB", bold))
            return "R", "RB"
    return "Helvetica", "Helvetica-Bold"


def _esc(t: object) -> str:
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_pdf(r: RunResult, out_path: Path, overlays: dict[str, Path]) -> Path:
    k = get_knowledge()
    F, FB = _fonts()
    st = {
        "t": ParagraphStyle("t", fontName=FB, fontSize=20, leading=25, textColor=STONE),
        "s": ParagraphStyle("s", fontName=F, fontSize=11, leading=15, textColor=TERRA, spaceAfter=8),
        "h": ParagraphStyle("h", fontName=FB, fontSize=13, leading=17, textColor=TERRA, spaceBefore=8, spaceAfter=5),
        "b": ParagraphStyle("b", fontName=F, fontSize=9.5, leading=13.5, textColor=STONE, spaceAfter=4),
        "c": ParagraphStyle("c", fontName=F, fontSize=8.3, leading=11, textColor=STONE),
        "ch": ParagraphStyle("ch", fontName=FB, fontSize=8.3, leading=11, textColor=colors.white),
        "n": ParagraphStyle("n", fontName=F, fontSize=8.3, leading=11, textColor=GREY),
    }
    P = lambda t, s="b": Paragraph(t, st[s])  # noqa: E731

    def tbl(rows: list[list], widths: list[float]) -> Table:
        data = [[Paragraph(_esc(x) if not str(x).startswith("<") else str(x), st["ch"] if i == 0 else st["c"]) for x in row] for i, row in enumerate(rows)]
        t = Table(data, colWidths=widths, repeatRows=1)
        sty = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.4, SAND2), ("BACKGROUND", (0, 0), (-1, 0), STONE),
               ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
        sty += [("BACKGROUND", (0, i), (-1, i), SAND) for i in range(2, len(rows), 2)]
        t.setStyle(TableStyle(sty))
        return t

    final = r.approval.final
    p = r.project
    s: list = [P("RESTORA — Restorasyon Şablonu", "t"), P(_esc(p.name), "s")]
    s.append(tbl([["Alan", "Değer"],
                  ["Konum", f"{p.location.label or ''} ({p.location.lat:.5f}, {p.location.lon:.5f})"],
                  ["Tescil / grup / sit", f"{'Tescilli' if p.registration.registered else 'Tescilsiz'} / {p.registration.group or '—'} / {p.registration.sit or '—'}"],
                  ["Mevcut → hedef işlev", f"{p.current_use or '—'} → {p.target_use or '—'}"],
                  ["Durum", "ONAYLANDI" if final else "TASLAK — müellif onayı tamamlanmadı"],
                  ["Hasar onayı", f"{r.approval.damages_approved_by or '—'} {r.approval.damages_approved_at or ''}"],
                  ["Senaryo seçimi", f"{r.approval.scenario_selected or '—'} — {r.approval.scenario_selected_by or '—'} {r.approval.scenario_selected_at or ''}"]],
                 [45 * mm, 129 * mm]))
    s.append(Spacer(1, 6))
    s.append(P(_esc(r.template.disclaimer if r.template else "Bu belge öneridir."), "n"))

    bp = r.building_profile
    if bp:
        s += [P("1. Yapı kimliği", "h"), tbl([["Alan", "Değer"],
              ["Yapı tipi", f"{bp.building_type} ({k.typologies[bp.typology]['label']})"], ["Dönem / üslup", f"{bp.period or '—'} / {bp.style or '—'}"],
              ["Taşıyıcı sistem", bp.structural_system or "—"], ["Malzemeler", ", ".join(bp.materials) or "—"], ["Elemanlar", ", ".join(bp.elements) or "—"],
              ["Güven / kaynak", f"{bp.confidence:.2f} / {bp.origin}"], ["Notlar", "; ".join(bp.notes) or "—"]], [45 * mm, 129 * mm])]
    if r.drawings:
        s.append(P("Çizimler: " + "; ".join(f"{d.file_id}: {len(d.layers)} katman, birim {d.units or 'tanımsız'}, sınırlar {d.extents_m or '—'}" for d in r.drawings), "n"))

    if r.site_context:
        c = r.site_context
        hz = c.hazard
        s += [P("2. Saha bağlamı", "h"), tbl([["Alan", "Değer"],
              ["Deprem tehlikesi (AFAD)", f"PGA DD-2: {hz.pga_dd2 if hz.pga_dd2 is not None else '—'} • {hz.note or ''}"],
              *([["Bölgesel referans (RESMÎ DEĞİL)",
                  f"{hz.reference.model} • PGA {hz.reference.pga} g • SA(0.2 s) {hz.reference.sa_0_2 if hz.reference.sa_0_2 is not None else '—'} g • "
                  f"SA(1.0 s) {hz.reference.sa_1_0 if hz.reference.sa_1_0 is not None else '—'} g • {hz.reference.return_period_years} yıl, {hz.reference.site} • "
                  f"{hz.reference.license or ''} • {hz.reference.note}"]] if hz.reference and hz.reference.pga is not None else []),
              ["İklim", f"{c.climate.source} {c.climate.period or ''}: Tmin ort. {c.climate.mean_tmin_c}, Tmax ort. {c.climate.mean_tmax_c} °C, yağış {c.climate.annual_precip_mm} mm/yıl, don günü {c.climate.frost_days_per_year}/yıl, don-çözülme {c.climate.freeze_thaw_cycles_per_year}/yıl"],
              ["Notlar", "; ".join(c.notes) or "—"]], [45 * mm, 129 * mm])]

    if r.structural_priority:
        sp = r.structural_priority
        s += [P("3. Yapısal değerlendirme önceliği", "h"),
              P(f"<b>Öncelik: {PRIORITY_TR[sp.level]}</b> — " + _esc("; ".join(sp.reasons))), P(_esc(sp.policy_note), "n")]

    s += [PageBreak(), P("4. Hasar envanteri", "h")]
    rows = [["#", "Hasar", "Yer", "Şiddet", "Olası neden", "Durum"]]
    for i, d in enumerate(r.damages, start=1):
        rows.append([str(i), d.label, d.location_text or "—", str(d.severity), ", ".join(k.label(c) for c in d.probable_causes) or "—",
                     {"accepted": "Kabul", "edited": "Düzeltildi", "rejected": "Reddedildi", "pending": "Bekliyor"}[d.review.status] + f" ({d.origin})"])
    s.append(tbl(rows, [8 * mm, 40 * mm, 42 * mm, 13 * mm, 45 * mm, 26 * mm]))
    for fid, path in overlays.items():
        if path.exists():
            img = RLImage(str(path))
            ratio = img.imageHeight / img.imageWidth
            img.drawWidth, img.drawHeight = 170 * mm, min(170 * mm * ratio, 120 * mm)
            img.drawWidth = img.drawHeight / ratio
            s += [Spacer(1, 6), KeepTogether([img, P(f"Overlay — dosya {fid}. Kutular yaklaşıktır; ölçü içermez. Kişisel veri: yüz ve plakalar otomatik bulanıklaştırılır (O6).", "n")])]

    if r.scenarios:
        s += [PageBreak(), P("5. Senaryolar", "h")]
        rows = [["Senaryo", "Özet", "Adım", "İlke skoru", "Açık uyarı"]]
        for sc in r.scenarios:
            rows.append([f"{sc.id} — {sc.label}", sc.summary or "—", str(len(sc.steps)), f"{sc.principle_score:.2f}", str(len(sc.violations))])
        s.append(tbl(rows, [36 * mm, 88 * mm, 12 * mm, 18 * mm, 20 * mm]))

    if r.template:
        t = r.template
        s += [P(f"6. Restorasyon şablonu — Senaryo {t.scenario_id}", "h")]
        # Tablolarda uzun kaynak kimlikleri yerine §10'daki sıra numarası ([1], [2]…); dar sütunda satır kırmaz
        ref_ids = list(dict.fromkeys([*t.sources, *(sid for ph in t.phases for x in ph.steps for sid in x.sources)]))
        ref_no = {sid: i + 1 for i, sid in enumerate(ref_ids)}
        cite = lambda ids: " ".join(f"[{ref_no[i]}]" for i in ids if i in ref_no)  # noqa: E731
        s.append(P("Kaynak sütunundaki numaralar §10 Kaynaklar listesine karşılık gelir.", "n"))
        for ph in t.phases:
            rows = [["Adım", "İş kalemi", "Malzeme (katalog)", "Teknik / not", "Kim / onay", "Kaynak"]]
            for x in ph.steps:
                who = ", ".join(ROLE_TR.get(rl, rl.replace("_", " ")) for rl in x.roles) + (" • KURUL" if x.needs_kurul else "") + (" • MÜHENDİS" if x.needs_engineer else "")
                rows.append([x.id, x.action + ("" if x.reversible else " (geri alınamaz)"), "; ".join(m.name for m in x.materials) or "—",
                             x.technique or "—", who or "—", cite(x.sources) or "kaynak yok"])
            s += [P(f"Aşama {ph.order}: {ph.name}", "b"), tbl(rows, [16 * mm, 38 * mm, 36 * mm, 42 * mm, 24 * mm, 18 * mm]), Spacer(1, 4)]
        if t.new_needs:
            s += [P("7. Yeni işlev ve ihtiyaçlar", "h"), tbl([["İhtiyaç", "Yaklaşım", "Kontrol"]] + [[n.need, n.approach, "; ".join(n.checks)] for n in t.new_needs], [34 * mm, 80 * mm, 60 * mm])]
        c = t.compliance
        s += [P("8. İlke uyum kontrolü", "h"), tbl([["İlke", "Durum"], ["Minimum müdahale", c.minimum_intervention], ["Geri dönüşebilirlik", c.reversibility],
              ["Malzeme uyumu", c.compatibility], ["Ayırt edilebilirlik", c.distinguishability], ["R1 yapısal politika", c.r1_structural_policy]], [45 * mm, 129 * mm])]
        sel = next((x for x in r.scenarios if x.id == t.scenario_id), None)
        if sel and sel.suggestions:
            s += [P("Model önerileri ve eleştirmen kararı", "b"),
                  tbl([["Öneri", "Karar"]] + [[x.text, ("Kabul — " if x.accepted else "RED — ") + (x.reason or "")] for x in sel.suggestions], [90 * mm, 84 * mm])]
        if c.open_warnings:
            s += [P("Açık uyarılar", "b"), tbl([["Başlık", "Mesaj", "Önem"]] + [[v.title or v.code, v.message, {"error": "hata", "warning": "uyarı"}.get(v.severity, v.severity)] for v in c.open_warnings], [34 * mm, 116 * mm, 24 * mm])]
        fz = t.feasibility
        if fz:
            def rng(v, unit: str) -> str:
                return f"{v[0]:,.0f} – {v[1]:,.0f} {unit}".replace(",", ".") if v else "Bant girilmemiş"
            area = f"{fz.floor_area_m2:,.0f} m²".replace(",", ".") if fz.floor_area_m2 else "girilmedi"
            s += [P("9. Ön fizibilite göstergeleri", "h"), tbl([["Gösterge", "Değer"],
                  ["Kapsam sınıfı", f"{ {'dar': 'Dar', 'orta': 'Orta', 'genis': 'Geniş'}[fz.scope_class]} ({fz.scope_points} puan) — " + "; ".join(fz.scope_reasons)],
                  ["İş kalemi / aşama", f"{fz.step_count} iş kalemi, {fz.phase_count} aşama"],
                  ["Gerekli disiplinler", ", ".join(fz.disciplines) or "—"],
                  ["Onay gerektiren adımlar", f"Kurul: {fz.kurul_steps} • Mühendis: {fz.engineer_steps} • Geri alınamaz: {fz.irreversible_steps} • Laboratuvar: {'evet' if fz.lab_required else 'hayır'}"],
                  ["Süreç kapıları (sıralı)", " → ".join(fz.process_gates)],
                  ["Toplam alan", area],
                  ["Maliyet bandı (TL/m²)", rng(fz.cost_try_per_m2, "TL/m²")],
                  ["Maliyet bandı (toplam)", rng(fz.cost_try_total, "TL") if fz.cost_try_total else ("Alan girilmedi" if fz.cost_try_per_m2 else "Bant girilmemiş")],
                  ["Süre bandı", rng(fz.duration_months, "ay")],
                  ["Bant kaynağı", fz.band_source or "— (data/rules/feasibility_bands.json uzman tarafından doldurulmalı)"]], [45 * mm, 129 * mm]),
                  P(_esc(fz.note), "n")]
        s += [P("10. Kaynaklar", "h")]
        for sid in ref_ids:
            src = k.sources.get(sid)
            if src:
                ref = f" • {_esc(src['verified_ref'])}" if src.get("verified") and src.get("verified_ref") else ""
                s.append(P(f"<b>[{ref_no[sid]}]</b> {_esc(src['title'])}{ref}{'' if src.get('verified') else ' <i>(özet; resmî metinle doğrulanmadı)</i>'} <font color='#7A736B'>({sid})</font>", "c"))
            else:  # kaynak kimliği bilgi tabanında yok: uydurma değil, açıkça işaretlenir
                s.append(P(f"<b>[{ref_no[sid]}]</b> {sid} — <i>bilgi tabanında bulunamadı</i>", "c"))

    if r.representative_image_path and Path(r.representative_image_path).exists():
        img = RLImage(r.representative_image_path, width=174 * mm, height=120 * mm, kind="proportional")
        s += [PageBreak(), P("Önce / sonra — temsili görünüm", "h"), img, P("<b>TEMSİLİ — özgün detay değildir.</b> Yapay zekâ ile üretilmiştir; proje kararı için kullanılamaz.", "b")]

    def deco(canvas, doc) -> None:  # noqa: ANN001
        canvas.saveState()
        canvas.setFillColor(TERRA)
        canvas.rect(0, A4[1] - 6, A4[0], 6, stroke=0, fill=1)
        canvas.setFont(F, 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(18 * mm, 10 * mm, f"RESTORA • {p.name} • öneri niteliğindedir")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, str(doc.page))
        if not final:
            canvas.setFont(FB, 80)
            canvas.setFillColor(colors.Color(0.64, 0.31, 0.18, alpha=0.12))
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(45)
            canvas.drawCentredString(0, 0, "TASLAK")
        canvas.restoreState()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
                            title=f"RESTORA - {p.name}", author="RESTORA")
    doc.build(s, onFirstPage=deco, onLaterPages=deco)
    return out_path
