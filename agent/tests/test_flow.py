"""Uçtan uca akış (mock): analiz, onay 1, senaryo ve eleştirmen, onay 2, PDF."""
import pytest
from pathlib import Path

from langgraph.types import Command

from restora_agent.critic import forbidden_hit
from restora_agent.graph import build_graph
from restora_agent.schemas import RunResult


def _run(project):
    g = build_graph()
    cfg = {"configurable": {"thread_id": "t-" + project.project_id}}
    g.invoke({"run": RunResult(run_id="t", project=project, status="running").model_dump(mode="json"), "round": 0}, cfg)
    return g, cfg


def test_full_flow(project):
    g, cfg = _run(project)
    snap = g.get_state(cfg)
    assert snap.interrupts and snap.interrupts[0].value["type"] == "damage_review"
    r = RunResult.model_validate(snap.values["run"])
    assert r.building_profile.typology == "kagir_anitsal"
    assert len(r.drawings) == 1 and "DUVAR" in r.drawings[0].layers and r.drawings[0].units == "m"
    assert len(r.damages) == 5
    assert r.structural_priority.level == "high"  # yapısal çatlak şiddet 3

    g.invoke(Command(resume={"reviewer": "mimar", "edits": [{"id": "D5", "status": "edited", "severity": 2}, {"id": "D3", "status": "rejected"}],
                             "added": [{"damage_type": "DMG-BIO", "severity": 1, "location_text": "saçak altı"}]}), cfg)
    snap = g.get_state(cfg)
    assert snap.interrupts[0].value["type"] == "scenario_selection"
    r = RunResult.model_validate(snap.values["run"])
    assert r.approval.damages_approved
    assert r.critic_rounds == 2, "eleştirmen ilk turda çimento önerisini yakalayıp yeniden planlatmalı"
    assert [s.id for s in r.scenarios] == ["A", "B", "C"]
    for sc in r.scenarios:
        iids = {s.intervention_id for s in sc.steps}
        assert {"INT-DOC-LAB", "INT-ENGINEER", "INT-MAINTENANCE-PLAN"} <= iids
        assert not [v for v in sc.violations if v.severity == "error"], sc.violations
        for st in sc.steps:
            for m in st.materials:
                assert m.id.startswith("MAT-") and forbidden_hit(m.name) is None
    b = next(s for s in r.scenarios if s.id == "B")
    assert any(s.intervention_id == "INT-NEW-USE-INDEPENDENT" for s in b.steps)  # butik otel → yeni işlev
    a = next(s for s in r.scenarios if s.id == "A")
    assert not any(s.intervention_id == "INT-NEW-USE-INDEPENDENT" for s in a.steps)
    assert all(d.id != "D3" or d.review.status == "rejected" for d in r.damages)

    g.invoke(Command(resume={"reviewer": "mimar", "scenario_id": "B", "note": "yatırımcı otel"}), cfg)
    snap = g.get_state(cfg)
    assert not snap.next
    r = RunResult.model_validate(snap.values["run"])
    assert r.status == "completed" and r.approval.final
    assert r.template.scenario_id == "B" and r.template.new_needs
    assert Path(r.pdf_path).exists() and Path(r.pdf_path).stat().st_size > 10_000
    assert "SRC-RESTORA-R1" in r.template.sources
    fz = r.template.feasibility
    assert fz and fz.scope_class in {"dar", "orta", "genis"} and fz.step_count == len(b.steps)
    assert fz.cost_try_per_m2 and fz.duration_months and fz.band_source, "bantlar kaynaklı olarak dolu"
    assert fz.cost_try_total is None  # test projesinde alan girilmedi
    assert "Restorasyon mimarı" in fz.disciplines and fz.process_gates[1].startswith("İnşaat mühendisi")


def test_feasibility_bands_and_area(project):
    """Bant doluysa TL/m² × alan = toplam; kapsam puanı şeffaf kurala uyar."""
    from restora_agent.feasibility import build_feasibility, scope_points
    from restora_agent.knowledge import get_knowledge
    from restora_agent.schemas import Damage, Scenario, Step, StructuralPriority

    k = get_knowledge()
    steps = [Step(id=f"S{i}", phase=1 + i % 3, intervention_id="INT-DOC-LAB", action="x", roles=["mimar"], reversible=i != 0) for i in range(10)]
    sc = Scenario(id="B", label="B", steps=steps)
    dmg = [Damage(id="D1", damage_type="DMG-CRACK-HAIRLINE", label="çatlak", severity=3)]
    prio = StructuralPriority(level="high")
    pts, why = scope_points(sc, dmg, prio)
    assert pts == 4 and len(why) == 4  # 10 adım +1, şiddet 3 +1, yüksek öncelik +1, geri alınamaz +1
    bands = [{"typology": "kagir_anitsal", "scope": "genis", "cost_try_per_m2": [1000, 2000], "duration_months": [6, 12], "source": "test"}]
    k2 = type(k)(**{**{f: getattr(k, f) for f in ("materials", "forbidden", "sources", "nodes", "edges", "phases", "typologies", "afad")}, "feasibility_bands": bands})
    fz = build_feasibility(k2, project.model_copy(update={"floor_area_m2": 300}), "kagir_anitsal", sc, dmg, prio)
    assert fz.scope_class == "genis" and fz.cost_try_total == (300_000, 600_000) and fz.duration_months == (6, 12)
    fz0 = build_feasibility(k2, project, "kagir_anitsal", sc, dmg, prio)
    assert fz0.cost_try_per_m2 == (1000, 2000) and fz0.cost_try_total is None  # alan yoksa toplam yok


def test_llm_critic_switch(project, monkeypatch):
    """LLM_CRITIC=false → model eleştirmeni çağrılmaz; kural eleştirmeni çalışmaya devam eder."""
    from restora_agent import llm as llm_mod
    from restora_agent.config import get_settings

    calls = []
    monkeypatch.setattr(llm_mod.LLMClient, "critic", lambda self, *a, **kw: calls.append(1) or [])
    monkeypatch.setenv("LLM_CRITIC", "false")
    get_settings.cache_clear()
    try:
        p = project.model_copy(update={"project_id": "p-nocritic"})
        g, cfg = _run(p)
        g.invoke(Command(resume={"reviewer": "mimar", "edits": [], "added": []}), cfg)
        r = RunResult.model_validate(g.get_state(cfg).values["run"])
        assert calls == [] and r.critic_rounds >= 1
    finally:
        monkeypatch.delenv("LLM_CRITIC")
        get_settings.cache_clear()


def test_face_blur(tmp_path, monkeypatch):
    """Yüz bulunan fotoğrafın bulanık kopyası kullanılır; özgün dosya değişmez."""
    pytest.importorskip("cv2")
    skd = pytest.importorskip("skimage.data")
    from PIL import Image

    from restora_agent import privacy
    from restora_agent.config import get_settings

    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "st"))
    get_settings.cache_clear()
    try:
        src = tmp_path / "kisi.jpg"
        Image.fromarray(skd.astronaut()).save(src)
        before = src.read_bytes()
        assert privacy.status().startswith("aktif (yüz")
        out = privacy.safe_image_path(str(src))
        assert out != str(src) and Path(out).exists() and src.read_bytes() == before
        assert privacy.detect_faces(Image.open(out)) == []  # bulanık kopyada yüz kalmamalı
        plain = tmp_path / "duvar.jpg"
        Image.new("RGB", (400, 300), (150, 120, 90)).save(plain)
        assert privacy.safe_image_path(str(plain)) == str(plain)
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_pafta_rendered(project):
    """Hasar işaretli fotoğraf varsa A3 yatay müdahale paftası üretilir."""
    PdfReader = pytest.importorskip("pypdf").PdfReader

    p = project.model_copy(update={"project_id": "p-pafta"})
    g, cfg = _run(p)
    g.invoke(Command(resume={"reviewer": "mimar", "edits": [], "added": []}), cfg)
    g.invoke(Command(resume={"reviewer": "mimar", "scenario_id": "B"}), cfg)
    r = RunResult.model_validate(g.get_state(cfg).values["run"])
    assert r.pafta_path and Path(r.pafta_path).exists()
    pg = PdfReader(r.pafta_path).pages
    w, h = float(pg[0].mediabox.width), float(pg[0].mediabox.height)
    assert w > h and abs(w - 1190.55) < 2  # A3 yatay
    txt = pg[0].extract_text()
    assert "LEJANT" in txt and "ÖLÇEKSİZ" in txt


def test_reference_hazard_not_afad(monkeypatch):
    """AFAD boşken resmî olmayan referans gelir, AFAD alanları boş kalır, etiket AFAD değildir."""
    from restora_agent import context
    from restora_agent.knowledge import get_knowledge

    k = get_knowledge()
    ref = [{"id": "REF-T", "lat": 36.120124, "lon": 36.253382, "model": "ESHM20 (EFEHR)", "pga": 0.42, "sa_0_2": 1.0, "sa_1_0": 0.3, "retrieved_on": "2026-11-29"}]
    monkeypatch.setattr(k, "hazard_ref", ref)
    hz = context.hazard_for(36.120124, 36.253382)
    assert hz.pga_dd2 is None and hz.ss_dd2 is None and hz.source == "AFAD TDTH"
    assert hz.reference and hz.reference.pga == 0.42 and "AFAD" not in hz.reference.model and "Resmî değildir" in hz.reference.note
    monkeypatch.setattr(k, "hazard_ref", [{**ref[0], "pga": None}])
    assert context.hazard_for(36.120124, 36.253382).reference is None  # değer girilmemişse referans da yok


def test_humanize_ids():
    """Ekranda kimlik değil ad görünür."""
    from restora_agent import humanize
    from restora_agent.knowledge import get_knowledge
    from restora_agent.schemas import Violation

    k = get_knowledge()
    v = humanize.violation(k, Violation(code="YENI_ISLEV_MEKANSAL_BUTUNLUK", message="Kireç (MAT-LIME-PUTTY) uygun (SRC-ICOMOS2003-REVERSIBLE); FORBID-CEMENT-MORTAR yok."))
    assert "MAT-" not in v.message and "SRC-" not in v.message and "FORBID-" not in v.message
    assert "Kireç kaymağı" in v.message and v.title == "Yeni islev mekansal butunluk"
    assert humanize.code_title("YASAK_MALZEME") == "Yasak malzeme"


def test_plate_blur(tmp_path):
    """Plaka biçimli metin bulanıklaşır; taş üzerindeki kitabe (açık zemin değil) korunur."""
    pytest.importorskip("cv2")
    from PIL import Image, ImageDraw, ImageFont

    from restora_agent import privacy

    font = next((f for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf") if Path(f).exists()), None)
    if font is None:
        pytest.skip("yazı tipi yok")

    def scene(plate: bool) -> Image.Image:
        im = Image.new("RGB", (1600, 1000), (175, 160, 135))
        d = ImageDraw.Draw(im)
        if plate:
            d.rounded_rectangle([500, 620, 1200, 900], 40, fill=(40, 45, 60))
            d.rectangle([700, 800, 960, 856], fill=(240, 240, 236), outline=(20, 20, 20), width=3)
            d.rectangle([700, 800, 722, 856], fill=(20, 60, 160))
            d.text((730, 806), "34 ABC 123", font=ImageFont.truetype(font, 38), fill=(15, 15, 15))
        else:
            d.text((900, 200), "1287", font=ImageFont.truetype(font, 90), fill=(120, 105, 85))
        return im

    car = scene(True)
    boxes = privacy.detect_plates(car)
    assert len(boxes) == 1 and 690 <= boxes[0][0] <= 740 and 780 <= boxes[0][1] <= 820
    assert privacy.detect_plates(privacy.blur_regions(car, boxes)) == []
    assert privacy.detect_plates(scene(False)) == []


def test_representative_image(tmp_path, monkeypatch):
    """Model çıktısı önce/sonra paneline dönüşür, 'TEMSİLİ' damgası görselin içinde; istek RESTORA başlığı taşır."""
    import base64
    import io

    import httpx
    from PIL import Image

    from restora_agent import llm as llm_mod
    from restora_agent.config import get_settings

    src = tmp_path / "cephe.jpg"
    Image.new("RGB", (1200, 800), (170, 150, 120)).save(src)
    buf = io.BytesIO()
    Image.new("RGB", (1024, 1024), (200, 190, 170)).save(buf, format="JPEG")
    fake = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    seen = {}

    class R:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"images": [{"image_url": {"url": fake}}]}}]}

    def post(url, headers, json, timeout):  # noqa: A002
        seen.update(headers=headers, model=json["model"], text=json["messages"][0]["content"][0]["text"])
        return R()

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setenv("MODEL_IMAGE", "google/gemini-3.1-flash-image")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    get_settings.cache_clear()
    try:
        c = llm_mod.LLMClient()
        c.mock = False
        out = c.representative_image(str(src), "B — dengeli", tmp_path / "rep.png")
        assert out and out.suffix == ".png"
        im = Image.open(out)
        assert im.height == 900 and im.width > 1500  # iki panel yan yana
        assert seen["headers"]["X-OpenRouter-Title"] == "RESTORA" and "plaka" in seen["text"] and seen["model"].endswith("flash-image")
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
