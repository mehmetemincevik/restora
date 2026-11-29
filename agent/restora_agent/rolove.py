"""Hasarları ölçekli rölöve üzerine işler.

Kullanıcı fotoğrafta ve DXF cephe rölövesinde aynı dört köşeyi işaretler (sol-alt, sağ-alt, sağ-üst, sol-üst).
Bu nokta çiftlerinden homografi hesaplanır ve onaylı hasar kutuları çizim koordinatlarına taşınır.
Çıktı, RESTORA_* katmanları eklenmiş DXF ve gerçek ölçekli PDF'tir.

İşaretlenen bölge tek düzlem kabul edilir; çıkıntı ve derinlik farkı sapma yaratır.
DXF'te birim tanımlı değilse ölçek yazılmaz. Sonuç müellif teyidi bekleyen bir taslaktır.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import ezdxf
from ezdxf import bbox
from ezdxf import path as dxfpath
from PIL import Image, ImageDraw

from .schemas import Damage, RunResult

UNITS_PER_M = {1: 39.3701, 2: 3.28084, 4: 1000.0, 5: 100.0, 6: 1.0}
SCALES = [20, 25, 50, 75, 100, 200, 250, 500, 1000]
SEV_ACI = {1: 3, 2: 2, 3: 30, 4: 1}  # yeşil, sarı, turuncu, kırmızı
SEV_RGB = {1: (46, 125, 50), 2: (249, 168, 37), 3: (230, 81, 0), 4: (198, 40, 40)}
SEV_TR = {1: "hafif", 2: "orta", 3: "ağır", 4: "çok ağır"}
CORNER_TR = ["sol-alt", "sağ-alt", "sağ-üst", "sol-üst"]


@dataclass
class Extents:
    minx: float
    miny: float
    maxx: float
    maxy: float

    @property
    def w(self) -> float:
        return max(self.maxx - self.minx, 1e-9)

    @property
    def h(self) -> float:
        return max(self.maxy - self.miny, 1e-9)


# ---------- çizim okuma ----------
def _polylines(msp) -> list[list[tuple[float, float]]]:  # noqa: ANN001
    """Model alanındaki çizgileri düz çoklu çizgilere çevirir (bloklar açılır, eğriler parçalanır)."""
    out: list[list[tuple[float, float]]] = []

    def visit(e, depth: int = 0) -> None:  # noqa: ANN001
        t = e.dxftype()
        if t == "INSERT" and depth < 4:
            try:
                for v in e.virtual_entities():
                    visit(v, depth + 1)
            except Exception:  # bozuk blok: atla
                return
            return
        if t == "LINE":
            out.append([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)])
            return
        if t in ("LWPOLYLINE", "POLYLINE", "CIRCLE", "ARC", "ELLIPSE", "SPLINE"):
            try:
                p = dxfpath.make_path(e)
                pts = [(v.x, v.y) for v in p.flattening(distance=0.01)]
                if len(pts) >= 2:
                    out.append(pts)
            except Exception:
                return

    for e in msp:
        visit(e)
    return out


def drawing_extents(doc) -> Extents:  # noqa: ANN001
    box = bbox.extents(doc.modelspace())
    if not box.has_data:
        raise ValueError("Çizimde çizgi bulunamadı")
    return Extents(box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y)


def render_png(dxf_path: str, out: Path, max_px: int = 1600) -> tuple[Path, Extents]:
    """Mobilde işaretleme için önizleme. Normalize (0–1, sol-üst köken) koordinat ↔ çizim koordinatı dönüşümü Extents ile."""
    doc = ezdxf.readfile(dxf_path)
    ext = drawing_extents(doc)
    pad = 0.03
    s = max_px / max(ext.w, ext.h)
    w, h = int(ext.w * s * (1 + 2 * pad)) + 1, int(ext.h * s * (1 + 2 * pad)) + 1
    im = Image.new("RGB", (w, h), (252, 250, 246))
    d = ImageDraw.Draw(im)
    ox, oy = ext.w * pad, ext.h * pad
    for pl in _polylines(doc.modelspace()):
        d.line([((x - ext.minx + ox) * s, h - (y - ext.miny + oy) * s) for x, y in pl], fill=(40, 40, 40), width=2)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    padded = Extents(ext.minx - ox, ext.miny - oy, ext.maxx + ox, ext.maxy + oy)
    return out, padded


def norm_to_world(p: tuple[float, float], ext: Extents) -> tuple[float, float]:
    return ext.minx + p[0] * ext.w, ext.maxy - p[1] * ext.h


# ---------- izdüşüm ----------
def homography(src: list[tuple[float, float]], dst: list[tuple[float, float]]):  # noqa: ANN201
    import numpy as np  # noqa: PLC0415

    a = []
    b = []
    for (x, y), (u, v) in zip(src, dst):
        a += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        b += [u, v]
    h = np.linalg.solve(np.array(a, float), np.array(b, float))
    return np.append(h, 1.0).reshape(3, 3)


def apply_h(hm, p: tuple[float, float]) -> tuple[float, float]:  # noqa: ANN001
    x, y = p
    w = hm[2, 0] * x + hm[2, 1] * y + hm[2, 2]
    return (hm[0, 0] * x + hm[0, 1] * y + hm[0, 2]) / w, (hm[1, 0] * x + hm[1, 1] * y + hm[1, 2]) / w


def _valid_quad(pts: list[tuple[float, float]]) -> bool:
    """Dört nokta dışbükey ve sıralı mı (çapraz işaretleme hatasını yakalar)."""
    sign = 0
    for i in range(4):
        (x1, y1), (x2, y2), (x3, y3) = pts[i], pts[(i + 1) % 4], pts[(i + 2) % 4]
        c = (x2 - x1) * (y3 - y2) - (y2 - y1) * (x3 - x2)
        if abs(c) < 1e-12:
            return False
        s = 1 if c > 0 else -1
        if sign and s != sign:
            return False
        sign = s
    return True


@dataclass
class Mapped:
    n: int
    damage: Damage
    poly: list[tuple[float, float]]
    actions: list[str]


def map_damages(r: RunResult, links: list[dict], drawing_file_id: str, ext: Extents, photo_sizes: dict[str, tuple[int, int]]) -> list[Mapped]:
    """links: [{photo_file_id, drawing_file_id, photo_pts[4] (0–1), drawing_pts[4] (önizleme 0–1)}]."""
    sc = next((s for s in r.scenarios if s.id == (r.approval.scenario_selected or "")), None)
    acts: dict[str, list[str]] = {}
    for st in sc.steps if sc else []:
        for d in st.addresses:
            acts.setdefault(d, []).append(st.action)
    out: list[Mapped] = []
    n = 0
    for ln in links:
        if ln["drawing_file_id"] != drawing_file_id:
            continue
        pw, ph = photo_sizes.get(ln["photo_file_id"], (1, 1))
        src = [(x * pw, y * ph) for x, y in ln["photo_pts"]]
        dst = [norm_to_world(tuple(p), ext) for p in ln["drawing_pts"]]
        if not (_valid_quad(src) and _valid_quad(dst)):
            raise ValueError("Dört nokta sırayla (sol-alt, sağ-alt, sağ-üst, sol-üst) ve kesişmeden işaretlenmeli")
        hm = homography(src, dst)
        for d in r.damages:
            if d.file_id != ln["photo_file_id"] or not d.bbox or d.review.status == "rejected":
                continue
            x, y, w, h = d.bbox
            corners = [(x * pw, (y + h) * ph), ((x + w) * pw, (y + h) * ph), ((x + w) * pw, y * ph), (x * pw, y * ph)]
            n += 1
            out.append(Mapped(n, d, [apply_h(hm, c) for c in corners], acts.get(d.id, [])))
    return out


def choose_scale(width_m: float, height_m: float, area_mm: tuple[float, float]) -> int | None:
    for den in SCALES:
        if width_m * 1000 / den <= area_mm[0] and height_m * 1000 / den <= area_mm[1]:
            return den
    return None


# ---------- DXF çıktı ----------
def write_dxf(src_path: str, out: Path, mapped: list[Mapped], r: RunResult, den: int | None, upm: float | None) -> Path:
    doc = ezdxf.readfile(src_path)
    msp = doc.modelspace()
    ext = drawing_extents(doc)
    for name, color in (("RESTORA_HASAR_1", 3), ("RESTORA_HASAR_2", 2), ("RESTORA_HASAR_3", 30), ("RESTORA_HASAR_4", 1),
                        ("RESTORA_NUMARA", 7), ("RESTORA_LEJANT", 7), ("RESTORA_ANTET", 7)):
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    # yazı yüksekliği: kağıtta 2.5 mm (ölçek biliniyorsa), değilse çizimin %1.2'si
    th = (2.5 * den / 1000 * upm) if (den and upm) else max(ext.w, ext.h) * 0.012
    for m in mapped:
        layer = f"RESTORA_HASAR_{m.damage.severity}"
        msp.add_lwpolyline(m.poly, close=True, dxfattribs={"layer": layer, "lineweight": 35})
        cx = sum(p[0] for p in m.poly) / 4
        cy = max(p[1] for p in m.poly)
        msp.add_text(f"[{m.n}]", height=th * 1.4, dxfattribs={"layer": "RESTORA_NUMARA"}).set_placement((cx, cy + th * 0.4))
    # lejant: çizimin sağında
    lx, ly = ext.maxx + th * 6, ext.maxy
    lines = ["HASAR VE MÜDAHALE LEJANTI (RESTORA — TASLAK)"]
    for m in mapped:
        lines.append(f"[{m.n}] {m.damage.label} — şiddet {m.damage.severity}/4 ({SEV_TR.get(m.damage.severity, '')})")
        for a in m.actions[:3]:
            lines.append(f"     • {a}")
    lines += ["", "Katmanlar: RESTORA_HASAR_1..4 (şiddete göre), RESTORA_NUMARA, RESTORA_LEJANT, RESTORA_ANTET",
              "Hasar sınırları fotoğraftan dört nokta izdüşümüyle aktarılmıştır; yaklaşıktır, yerinde teyit edilmelidir."]
    for i, t in enumerate(lines):
        msp.add_text(t, height=th, dxfattribs={"layer": "RESTORA_LEJANT"}).set_placement((lx, ly - i * th * 1.7))
    # antet
    aw, ah = th * 70, th * 14
    ax, ay = lx, ly - len(lines) * th * 1.7 - th * 4 - ah
    msp.add_lwpolyline([(ax, ay), (ax + aw, ay), (ax + aw, ay + ah), (ax, ay + ah)], close=True, dxfattribs={"layer": "RESTORA_ANTET"})
    scale_txt = f"ÖLÇEK 1/{den}" if den else "ÖLÇEK BELİRSİZ (çizim birimi tanımsız)"
    rows = [f"PROJE: {r.project.name}", "PAFTA: Rölöve üzerine hasar tespit ve müdahale işlemesi — TASLAK",
            f"{scale_txt}   TARİH: {date.today():%d.%m.%Y}", "Müellif mimar / İnşaat mühendisi / Konservatör: ad, imza, tarih",
            "RESTORA önerisidir; kurul başvurusu yerine geçmez."]
    for i, t in enumerate(rows):
        msp.add_text(t, height=th, dxfattribs={"layer": "RESTORA_ANTET"}).set_placement((ax + th, ay + ah - th * 2 - i * th * 2.3))
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out)
    return out


# ---------- PDF çıktı ----------
def write_pdf(src_path: str, out: Path, mapped: list[Mapped], r: RunResult, upm: float | None) -> tuple[Path, int | None]:
    from reportlab.lib import colors  # noqa: PLC0415
    from reportlab.lib.pagesizes import A1, landscape  # noqa: PLC0415
    from reportlab.lib.styles import ParagraphStyle  # noqa: PLC0415
    from reportlab.lib.units import mm  # noqa: PLC0415
    from reportlab.pdfgen import canvas as rl_canvas  # noqa: PLC0415
    from reportlab.platypus import Frame, Paragraph  # noqa: PLC0415

    from .pdf import _esc, _fonts  # noqa: PLC0415

    doc = ezdxf.readfile(src_path)
    ext = drawing_extents(doc)
    for m in mapped:  # hasar kutuları çizim dışına taşabilir
        for x, y in m.poly:
            ext = Extents(min(ext.minx, x), min(ext.miny, y), max(ext.maxx, x), max(ext.maxy, y))
    F, FB = _fonts()
    W, H = landscape(A1)
    margin, col = 15 * mm, 200 * mm
    area = ((W - 2 * margin - col - 10 * mm) / mm, (H - 2 * margin - 20 * mm) / mm)
    den = choose_scale(ext.w / upm, ext.h / upm, area) if upm else None
    if den:
        k = (1000 / den / upm) * mm  # çizim birimi → pt
    else:
        k = min(area[0] * mm / ext.w, area[1] * mm / ext.h)
    ox = margin + (area[0] * mm - ext.w * k) / 2
    oy = margin + 15 * mm + (area[1] * mm - ext.h * k) / 2

    def P(x: float, y: float) -> tuple[float, float]:
        return ox + (x - ext.minx) * k, oy + (y - ext.miny) * k

    c = rl_canvas.Canvas(str(out), pagesize=(W, H))
    c.setTitle(f"RESTORA rölöve işlemesi - {r.project.name}")
    c.setStrokeColor(colors.HexColor("#3E3A35"))
    c.setLineWidth(1.2)
    c.rect(margin / 2, margin / 2, W - margin, H - margin)
    c.setLineWidth(0.35)
    c.setStrokeColor(colors.HexColor("#2B2622"))
    for pl in _polylines(doc.modelspace()):
        p = c.beginPath()
        p.moveTo(*P(*pl[0]))
        for q in pl[1:]:
            p.lineTo(*P(*q))
        c.drawPath(p, stroke=1, fill=0)
    for m in mapped:
        rgb = SEV_RGB.get(m.damage.severity, (163, 80, 46))
        col_ = colors.Color(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
        c.setStrokeColor(col_)
        c.setFillColor(colors.Color(col_.red, col_.green, col_.blue, alpha=0.18))
        c.setLineWidth(1.6)
        p = c.beginPath()
        p.moveTo(*P(*m.poly[0]))
        for q in m.poly[1:]:
            p.lineTo(*P(*q))
        p.close()
        c.drawPath(p, stroke=1, fill=1)
        tx, ty = P(sum(q[0] for q in m.poly) / 4, max(q[1] for q in m.poly))
        c.setFillColor(col_)
        c.setFont(FB, 11)
        c.drawCentredString(tx, ty + 3, f"[{m.n}]")
    # ölçek çubuğu
    c.setFillColor(colors.HexColor("#3E3A35"))
    c.setFont(F, 9)
    if den:
        bar_m = next(b for b in (0.5, 1, 2, 5, 10, 20, 50) if b * 1000 / den >= 30)
        bl = bar_m * 1000 / den * mm
        c.setLineWidth(2)
        c.line(margin, margin + 4 * mm, margin + bl, margin + 4 * mm)
        c.drawString(margin, margin + 6 * mm, f"0 — {bar_m:g} m   •   ÖLÇEK 1/{den} (A1 kağıda %100 basıldığında)")
    else:
        c.drawString(margin, margin + 6 * mm, "ÖLÇEK BELİRSİZ: çizim birimi tanımsız ($INSUNITS). Ölçü alınamaz.")
    # sağ sütun: lejant + antet
    st = ParagraphStyle("c", fontName=F, fontSize=9, leading=12)
    sh = ParagraphStyle("h", fontName=FB, fontSize=12, leading=15, textColor=colors.HexColor("#A3502E"), spaceAfter=4)
    story = [Paragraph("HASAR VE MÜDAHALE LEJANTI", sh)]
    if not mapped:
        story.append(Paragraph("Bu çizime aktarılmış hasar yok.", st))
    for m in mapped:
        rgb = "#%02x%02x%02x" % SEV_RGB.get(m.damage.severity, (163, 80, 46))
        story.append(Paragraph(f'<font color="{rgb}"><b>[{m.n}]</b></font> <b>{_esc(m.damage.label)}</b> — şiddet {m.damage.severity}/4', st))
        for a in m.actions[:3]:
            story.append(Paragraph(f"• {_esc(a)}", st))
    story.append(Paragraph("&nbsp;", st))
    story.append(Paragraph("Hasar sınırları fotoğraftan dört nokta izdüşümüyle aktarılmıştır (tek düzlem varsayımı); yaklaşıktır, yerinde ölçülerek teyit edilmelidir. Yapısal değerlendirme inşaat mühendisine aittir (R1).", st))
    cx0 = W - margin - col
    Frame(cx0, margin + 75 * mm, col, H - 2 * margin - 75 * mm, showBoundary=0).addFromList(story, c)
    c.setStrokeColor(colors.HexColor("#3E3A35"))
    c.setLineWidth(0.8)
    c.rect(cx0, margin, col, 70 * mm)
    c.setFillColor(colors.HexColor("#3E3A35"))
    rows = [(FB, 11, r.project.name), (F, 9, "Rölöve üzerine hasar tespit ve müdahale işlemesi — TASLAK"),
            (F, 9, f"Ölçek: {'1/' + str(den) if den else 'belirsiz'}   •   Tarih: {date.today():%d.%m.%Y}"),
            (F, 9, f"Senaryo: {r.approval.scenario_selected or '—'}   •   Hasar onayı: {r.approval.damages_approved_by or '—'}"),
            (F, 8, "RESTORA önerisidir; kurul başvurusu yerine geçmez.")]
    for i, (fn, fs, t) in enumerate(rows):
        c.setFont(fn, fs)
        c.drawString(cx0 + 4 * mm, margin + 62 * mm - i * 6.5 * mm, t[:110])
    for j, role in enumerate(["Müellif mimar", "İnşaat mühendisi", "Konservatör"]):
        x = cx0 + j * col / 3
        c.rect(x, margin, col / 3, 26 * mm)
        c.setFont(FB, 7)
        c.drawString(x + 2 * mm, margin + 22 * mm, role.upper())
        c.setFont(F, 7)
        c.drawString(x + 2 * mm, margin + 3 * mm, "Ad / imza / tarih")
    c.saveState()
    c.setFont(FB, 160)
    c.setFillColor(colors.Color(0.64, 0.31, 0.18, alpha=0.08))
    c.translate(W / 2, H / 2)
    c.rotate(25)
    c.drawCentredString(0, 0, "TASLAK")
    c.restoreState()
    c.showPage()
    c.save()
    return out, den


def build(r: RunResult, links: list[dict], resolve, run_dir: Path, preview_extents: dict[str, Extents], extra_files: list | None = None) -> dict:  # noqa: ANN001
    """Her çizim için DXF + PDF üretir. Dönen sözlük: {drawing_file_id: {dxf, pdf, scale, count}}.
    extra_files: analiz başladıktan sonra projeye eklenen DXF'ler."""
    files = {f.id: f for f in r.project.files}
    for f in extra_files or []:
        files.setdefault(f.id, f)
    sizes: dict[str, tuple[int, int]] = {}
    for ln in links:
        fid = ln["photo_file_id"]
        if fid not in files:
            raise ValueError(f"Fotoğraf bulunamadı: {fid}")
        with Image.open(resolve(files[fid].path)) as im:
            sizes[fid] = im.size
    result = {}
    for did in sorted({ln["drawing_file_id"] for ln in links}):
        f = files.get(did)
        if not f or f.kind != "drawing_dxf":
            raise ValueError(f"DXF çizim bulunamadı: {did}")
        src = resolve(f.path)
        ext = preview_extents.get(did) or render_png(src, run_dir / f"drawing_{did}.png")[1]
        mapped = map_damages(r, links, did, ext, sizes)
        units = ezdxf.readfile(src).header.get("$INSUNITS", 0)
        upm = UNITS_PER_M.get(units)
        pdf, den = write_pdf(src, run_dir / f"rolove_{did}.pdf", mapped, r, upm)
        dxf = write_dxf(src, run_dir / f"rolove_{did}.dxf", mapped, r, den, upm)
        result[did] = {"dxf": str(dxf), "pdf": str(pdf), "scale": den, "count": len(mapped)}
    return result

