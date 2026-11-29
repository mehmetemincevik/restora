"""Müdahale paftası taslağı (A3 yatay).

Her hasar fotoğrafı için bir pafta: solda işaretli fotoğraf (overlay, yüzler bulanık), sağda numaralı hasar ve müdahale
lejantı, altta antet (pafta başlığı + boş imza kutuları). Ölçekli rölöve DEĞİLDİR; kurul başvurusunda müellifin ölçekli
çizimi üzerine işlenecek bir ön çalışmadır. Onaylanmamışsa TASLAK filigranı taşır.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Frame, Paragraph

from .pdf import _esc, _fonts
from .schemas import RunResult

STONE = colors.HexColor("#3E3A35")
TERRA = colors.HexColor("#A3502E")
GREY = colors.HexColor("#6B6B6B")
SEV = {1: colors.HexColor("#2E7D32"), 2: colors.HexColor("#F9A825"), 3: colors.HexColor("#E65100"), 4: colors.HexColor("#C62828")}
SEV_TR = {1: "1 — hafif", 2: "2 — orta", 3: "3 — ağır", 4: "4 — çok ağır"}


def render_pafta(r: RunResult, out_path: Path, overlays: dict[str, Path]) -> Path | None:
    """Overlay'i olan her fotoğraf için bir A3 pafta. Hiç overlay yoksa None."""
    pages = [(fid, p) for fid, p in overlays.items() if p.exists()]
    if not pages:
        return None
    F, FB = _fonts()
    W, H = landscape(A3)
    M = 10 * mm
    st_c = ParagraphStyle("c", fontName=F, fontSize=8.5, leading=11, textColor=STONE)
    st_h = ParagraphStyle("h", fontName=FB, fontSize=11, leading=14, textColor=TERRA, spaceAfter=3)
    st_n = ParagraphStyle("n", fontName=F, fontSize=7.5, leading=9.5, textColor=GREY)
    sc = next((s for s in r.scenarios if s.id == (r.approval.scenario_selected or "")), None)
    steps_by_dmg: dict[str, list] = {}
    for s in sc.steps if sc else []:
        for d in s.addresses:
            steps_by_dmg.setdefault(d, []).append(s)
    final = r.approval.final
    p = r.project
    out_path.parent.mkdir(parents=True, exist_ok=True)
    c = rl_canvas.Canvas(str(out_path), pagesize=(W, H))
    c.setTitle(f"RESTORA müdahale paftası - {p.name}")
    total = len(pages)
    for n, (fid, img_path) in enumerate(pages, start=1):
        damages = [d for d in r.damages if d.file_id == fid]  # numaralar overlay ile aynı kalsın diye reddedilenler sayılır
        # çerçeve
        c.setStrokeColor(STONE)
        c.setLineWidth(1.2)
        c.rect(M, M, W - 2 * M, H - 2 * M)
        legend_w = 135 * mm
        title_h = 48 * mm
        img_box = (M + 5 * mm, M + title_h + 5 * mm, W - 2 * M - legend_w - 15 * mm, H - 2 * M - title_h - 10 * mm)
        # fotoğraf
        ir = ImageReader(str(img_path))
        iw, ih = ir.getSize()
        scale = min(img_box[2] / iw, img_box[3] / ih)
        dw, dh = iw * scale, ih * scale
        c.drawImage(ir, img_box[0] + (img_box[2] - dw) / 2, img_box[1] + (img_box[3] - dh) / 2, dw, dh)
        c.setFont(F, 7.5)
        c.setFillColor(GREY)
        c.drawString(img_box[0], img_box[1] - 4 * mm, f"Dosya {fid} • Kutular yaklaşıktır, ölçü içermez • Yüz ve plakalar bulanıklaştırılmıştır (O6)")
        # lejant
        lx = W - M - legend_w - 5 * mm
        c.setStrokeColor(GREY)
        c.setLineWidth(0.5)
        c.line(lx - 5 * mm, M + title_h, lx - 5 * mm, H - M)
        story = [Paragraph("HASAR VE MÜDAHALE LEJANTI", st_h)]
        if not any(d.review.status != "rejected" for d in damages):
            story.append(Paragraph("Bu fotoğrafta işaretli hasar yok.", st_c))
        for i, d in enumerate(damages, start=1):
            if d.review.status == "rejected":
                continue
            col = SEV.get(d.severity, TERRA).hexval().replace("0x", "#")
            acts = steps_by_dmg.get(d.id, [])
            act_txt = "<br/>".join(f"• {_esc(s.action)}" + (" <i>[kurul]</i>" if s.needs_kurul else "") + (" <i>[mühendis]</i>" if s.needs_engineer else "") for s in acts[:4]) or "• Senaryoda doğrudan adım yok; genel aşamalara bakınız."
            mats = sorted({(m.id, m.name) for s in acts for m in s.materials})
            mat_txt = ", ".join(n for _, n in mats[:4])
            story.append(Paragraph(f'<font color="{col}"><b>[{i}]</b></font> <b>{_esc(d.label)}</b> — şiddet {SEV_TR.get(d.severity, d.severity)}'
                                   + (f" — {_esc(d.location_text)}" if d.location_text else "")
                                   + (" <i>(kullanıcı ekledi)</i>" if d.origin == "user" else ""), st_c))
            story.append(Paragraph(act_txt + (f"<br/><font color='#6B6B6B'>Malzeme: {_esc(mat_txt)}</font>" if mat_txt else ""), st_c))
            story.append(Paragraph("&nbsp;", st_n))
        story.append(Paragraph("ŞİDDET RENKLERİ", st_h))
        story.append(Paragraph(" &nbsp; ".join(f'<font color="{SEV[s].hexval().replace("0x", "#")}">■</font> {SEV_TR[s]}' for s in SEV), st_c))
        story.append(Paragraph("&nbsp;", st_n))
        story.append(Paragraph("NOTLAR", st_h))
        story.append(Paragraph("1. Bu pafta ölçekli rölöve değildir; kurul başvurusunda yetkili müellifin ölçekli rölöve/restorasyon "
                               "paftası üzerine işlenmelidir (Yapı Esasları Yönetmeliği md. 4, 9).<br/>"
                               "2. Yapısal güvenlik yorumu içermez; [mühendis] işaretli adımlar inşaat mühendisi değerlendirmesine bağlıdır (R1).<br/>"
                               "3. Çimento esaslı malzeme kullanılmaz; tüm malzemeler RESTORA kataloğundandır.", st_n))
        Frame(lx, M + title_h + 3 * mm, legend_w, H - 2 * M - title_h - 6 * mm, showBoundary=0).addFromList(story, c)
        # antet
        c.setStrokeColor(STONE)
        c.setLineWidth(1)
        c.line(M, M + title_h, W - M, M + title_h)
        cells = [
            ("PROJE", p.name), ("KONUM", f"{p.location.label or ''} ({p.location.lat:.5f}, {p.location.lon:.5f})"),
            ("PAFTA", f"Müdahale paftası taslağı — P-{n:02d}/{total:02d}"), ("ÖLÇEK", "ÖLÇEKSİZ (fotoğraf üzerine işaretleme)"),
            ("SENARYO", f"{sc.id} — {sc.label}" if sc else "—"), ("TARİH", date.today().strftime("%d.%m.%Y")),
            ("DURUM", "ONAYLANDI (RESTORA iş akışı)" if final else "TASLAK"), ("HASAR ONAYI", r.approval.damages_approved_by or "—"),
        ]
        cw = (W - 2 * M - 3 * 45 * mm) / 4
        for j, (lab, val) in enumerate(cells):
            x = M + (j % 4) * cw
            y = M + title_h - (j // 4 + 1) * (title_h / 2)
            c.setStrokeColor(GREY)
            c.setLineWidth(0.4)
            c.rect(x, y, cw, title_h / 2)
            c.setFont(FB, 7)
            c.setFillColor(GREY)
            c.drawString(x + 2.5 * mm, y + title_h / 2 - 5 * mm, lab)
            Frame(x + 1 * mm, y + 1 * mm, cw - 2 * mm, title_h / 2 - 7 * mm, leftPadding=1.5 * mm, topPadding=0, bottomPadding=0, showBoundary=0).addFromList(
                [Paragraph(_esc(str(val)), ParagraphStyle("v", fontName=FB if lab in ("PAFTA", "DURUM") else F, fontSize=9, leading=11, textColor=STONE))], c)
        for j, role in enumerate(["Müellif mimar", "İnşaat mühendisi", "Konservatör"]):
            x = W - M - (3 - j) * 45 * mm
            c.rect(x, M, 45 * mm, title_h)
            c.setFont(FB, 7)
            c.drawString(x + 2.5 * mm, M + title_h - 5 * mm, role.upper())
            c.setFont(F, 7)
            c.drawString(x + 2.5 * mm, M + 4 * mm, "Ad / imza / tarih")
        c.setFont(FB, 8)
        c.setFillColor(TERRA)
        c.drawString(M + 2 * mm, H - M + 2.5 * mm, "RESTORA • öneri niteliğindedir • kurul başvurusu yerine geçmez")
        if not final:
            c.saveState()
            c.setFont(FB, 140)
            c.setFillColor(colors.Color(0.64, 0.31, 0.18, alpha=0.10))
            c.translate(W / 2, H / 2)
            c.rotate(30)
            c.drawCentredString(0, 0, "TASLAK")
            c.restoreState()
        c.showPage()
    c.save()
    return out_path
