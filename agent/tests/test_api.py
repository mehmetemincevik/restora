import time

from fastapi.testclient import TestClient


def _wait(c, rid, status, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = c.get(f"/runs/{rid}").json()
        if r["status"] == status:
            return r
        assert r["status"] != "failed", r.get("error")
        time.sleep(0.2)
    raise AssertionError(f"{status} beklenirken zaman aşımı: {r['status']}")


def test_api_flow(project):
    from restora_agent.main import app

    c = TestClient(app)
    assert c.get("/health").json()["llm_mode"] == "mock"
    rid = c.post("/runs", json=project.model_dump(mode="json")).json()["run_id"]
    _wait(c, rid, "awaiting_damage_review")
    assert c.post(f"/runs/{rid}/scenario-selection", json={"reviewer": "m", "scenario_id": "A"}).status_code == 409
    assert c.post(f"/runs/{rid}/damage-review", json={"reviewer": "m"}).status_code == 200
    _wait(c, rid, "awaiting_scenario_selection")
    assert c.post(f"/runs/{rid}/scenario-selection", json={"reviewer": "m", "scenario_id": "A"}).status_code == 200
    r = _wait(c, rid, "completed")
    assert r["template"]["scenario_id"] == "A"
    pdf = c.get(f"/runs/{rid}/pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert c.get(f"/runs/{rid}/overlay/f1").status_code == 200
    with c.stream("GET", f"/runs/{rid}/events") as s:
        body = "".join(s.iter_text())
    assert "event: completed" in body and "compliance" in body

    # Agent yeniden başlamış gibi bellek boşaltılır; olaylar dosyadan gelir, seq kaldığı yerden sürer
    from restora_agent import events

    n = len(events.since(rid, 0))
    events._forget()
    again = events.since(rid, 0)
    assert len(again) == n and again[-1]["type"] == "completed"
    assert [e["seq"] for e in again] == list(range(n))
    events.emit(rid, "note", message="yeniden başlatma sonrası")
    assert events.since(rid, n)[0]["seq"] == n
    assert events.since("../../etc", 0) == [] and events.since("yok-boyle-bir-run", 0) == []


def test_run_visible_immediately_and_persisted(project):
    """POST sonrası GET hemen 200 döner (yarış yok); durum SQLite'ta kalıcıdır."""
    from restora_agent import main
    from restora_agent.graph import build_graph

    c = TestClient(main.app)
    p = project.model_copy(update={"project_id": "p-persist"})
    rid = c.post("/runs", json=p.model_dump(mode="json")).json()["run_id"]
    assert c.get(f"/runs/{rid}").status_code == 200
    _wait(c, rid, "awaiting_damage_review")
    assert type(main.GRAPH.checkpointer).__name__ == "SqliteSaver"
    g2 = build_graph(main.GRAPH.checkpointer)  # "yeniden başlamış" agent aynı veritabanını okur
    snap = g2.get_state({"configurable": {"thread_id": rid}})
    assert snap.interrupts and snap.values["run"]["run_id"] == rid


def test_agent_token(monkeypatch):
    """AGENT_TOKEN tanımlıyken başlıksız istek 401; /health açık."""
    from restora_agent import main
    from restora_agent.config import get_settings

    monkeypatch.setenv("AGENT_TOKEN", "gizli")
    get_settings.cache_clear()
    try:
        c = TestClient(main.app)
        assert c.get("/health").status_code == 200
        assert c.get("/runs/yok").status_code == 401
        assert c.get("/runs/yok", headers={"x-agent-token": "yanlis"}).status_code == 401
        assert c.get("/runs/yok", headers={"x-agent-token": "gizli"}).status_code == 404
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_rolove_overlay(project, storage):
    """Fotoğraf ve cephe köşeleri eşlenince hasarlar ölçekli DXF/PDF'te doğru yere düşer."""
    import ezdxf
    from pypdf import PdfReader

    from restora_agent import main
    from restora_agent.rolove import Extents

    # 12 m x 8 m cephe (metre), pencereler
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (12, 0), (12, 8), (0, 8)], close=True)
    for x in (2, 5, 8):
        msp.add_lwpolyline([(x, 4), (x + 1.2, 4), (x + 1.2, 6), (x, 6)], close=True)
    doc.saveas(storage / "cephe_rolove.dxf")
    p = project.model_copy(update={"project_id": "p-rolove"})
    p.files.append(type(p.files[0])(id="d1", path="cephe_rolove.dxf", filename="cephe_rolove.dxf"))

    c = TestClient(main.app)
    rid = c.post("/runs", json=p.model_dump(mode="json")).json()["run_id"]
    _wait(c, rid, "awaiting_damage_review")
    c.post(f"/runs/{rid}/damage-review", json={"reviewer": "m"})
    _wait(c, rid, "awaiting_scenario_selection")
    c.post(f"/runs/{rid}/scenario-selection", json={"reviewer": "m", "scenario_id": "B"})
    r = _wait(c, rid, "completed")

    png = c.get(f"/runs/{rid}/drawing/d1")
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    ext = Extents(**__import__("json").loads((main.run_dir(rid) / "drawing_d1.png").with_suffix(".json").read_text()))
    to_norm = lambda x, y: ((x - ext.minx) / ext.w, (ext.maxy - y) / ext.h)  # noqa: E731
    # fotoğrafın tamamı cephenin tamamı kabul edilir: sol-alt, sağ-alt, sağ-üst, sol-üst
    link = {"photo_file_id": "f1", "drawing_file_id": "d1",
            "photo_pts": [(0, 1), (1, 1), (1, 0), (0, 0)],
            "drawing_pts": [to_norm(0, 0), to_norm(12, 0), to_norm(12, 8), to_norm(0, 8)]}
    bad = dict(link, drawing_pts=[link["drawing_pts"][i] for i in (0, 2, 1, 3)])  # çapraz sıralama
    assert c.post(f"/runs/{rid}/rolove", json={"links": [bad]}).status_code == 422
    res = c.post(f"/runs/{rid}/rolove", json={"links": [link]})
    assert res.status_code == 200, res.text
    out = res.json()["d1"]
    n = sum(1 for d in r["damages"] if d["file_id"] == "f1" and d["bbox"] and d["review"]["status"] != "rejected")
    assert out["count"] == n and out["scale"] in (20, 25, 50)

    # ilk hasar kutusu çizimde beklenen yerde mi (x*12, (1-y-h)*8)
    d0 = next(d for d in r["damages"] if d["file_id"] == "f1" and d["bbox"])
    bx, by, bw, bh = d0["bbox"]
    out_doc = ezdxf.readfile(main.run_dir(rid) / "rolove_d1.dxf")
    polys = [e for e in out_doc.modelspace().query("LWPOLYLINE") if e.dxf.layer.startswith("RESTORA_HASAR_")]
    assert len(polys) == n
    pts = list(polys[0].get_points("xy"))
    assert abs(pts[0][0] - bx * 12) < 1e-6 and abs(pts[0][1] - (1 - by - bh) * 8) < 1e-6
    assert abs(pts[2][0] - (bx + bw) * 12) < 1e-6 and abs(pts[2][1] - (1 - by) * 8) < 1e-6
    assert "RESTORA_LEJANT" in out_doc.layers and "RESTORA_ANTET" in out_doc.layers

    pdf = c.get(f"/runs/{rid}/rolove/d1.pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    page = PdfReader(main.run_dir(rid) / "rolove_d1.pdf").pages[0]
    assert abs(float(page.mediabox.width) - 2383.94) < 2  # A1 yatay
    assert "ÖLÇEK 1/" in page.extract_text()
    assert c.get(f"/runs/{rid}/rolove/d1.dxf").status_code == 200
    assert c.get(f"/runs/{rid}/rolove/d1.dxf").status_code == 200

    # Analizden sonra eklenen DXF de yeni analiz gerekmeden işlenebilmeli
    import shutil

    shutil.copy(storage / "cephe_rolove.dxf", storage / "geç_eklenen.dxf")
    late = {"id": "d2", "path": "geç_eklenen.dxf", "filename": "geç_eklenen.dxf", "kind": "drawing_dxf"}
    assert c.get(f"/runs/{rid}/drawing/d2").status_code == 404  # henüz bildirilmedi
    evil = {"id": "d3", "path": "../../etc/passwd", "filename": "x.dxf", "kind": "drawing_dxf"}
    listed = c.post(f"/runs/{rid}/drawings", json={"files": [late, evil]}).json()
    ids = {x["id"] for x in listed}
    assert {"d1", "d2"} <= ids and "d3" not in ids  # yol kaçışı reddedildi
    assert c.get(f"/runs/{rid}/drawing/d2").status_code == 200
    ext2 = Extents(**__import__("json").loads((main.run_dir(rid) / "drawing_d2.png").with_suffix(".json").read_text()))
    n2 = lambda x, y: ((x - ext2.minx) / ext2.w, (ext2.maxy - y) / ext2.h)  # noqa: E731
    link2 = dict(link, drawing_file_id="d2", drawing_pts=[n2(0, 0), n2(12, 0), n2(12, 8), n2(0, 8)])
    res2 = c.post(f"/runs/{rid}/rolove", json={"links": [link2]})
    assert res2.status_code == 200, res2.text
    assert res2.json()["d2"]["count"] == n
