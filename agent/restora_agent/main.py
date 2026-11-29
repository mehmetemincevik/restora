"""Agent HTTP servisi. Yalnızca iç ağdan (NestJS API) çağrılır; mobil uygulama doğrudan erişmez."""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse, StreamingResponse
from langgraph.types import Command

from .config import get_settings
from .events import emit, since
from .graph import build_graph
from .knowledge import get_knowledge
from .nodes.template_node import run_dir
from .schemas import DamageReview, InputFile, ProjectInput, RunResult, ScenarioSelection

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("restora.agent")

@contextlib.asynccontextmanager
async def _lifespan(_app):  # noqa: ANN001, ANN202
    _resume_unfinished()
    yield


app = FastAPI(title="RESTORA Agent", version="0.1.0", lifespan=_lifespan)


@app.middleware("http")
async def _agent_token(request, call_next):  # noqa: ANN001, ANN201
    """AGENT_TOKEN tanımlıysa /health dışındaki her istek x-agent-token başlığını ister (agent'a yalnız API konuşur)."""
    import hmac  # noqa: PLC0415

    from fastapi.responses import JSONResponse  # noqa: PLC0415

    want = get_settings().agent_token
    if want and request.url.path != "/health":
        got = request.headers.get("x-agent-token", "")
        if not hmac.compare_digest(got, want):
            return JSONResponse({"detail": "Yetkisiz"}, status_code=401)
    return await call_next(request)


def _checkpointer():  # noqa: ANN202
    """Çalıştırma durumu SQLite'ta kalıcı (CHECKPOINT_DB=memory ise bellekte; testler için)."""
    s = get_settings()
    if s.checkpoint_db == "memory":
        return None
    from langgraph.checkpoint.sqlite import SqliteSaver  # noqa: PLC0415

    path = s.storage_dir / "agent_state.sqlite" if not s.checkpoint_db else s.checkpoint_db
    path.parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver(sqlite3.connect(str(path), check_same_thread=False))


GRAPH = build_graph(_checkpointer())
_errors: dict[str, str] = {}
_busy: set[str] = set()
_pending: dict[str, RunResult] = {}  # ilk kontrol noktası yazılana kadar (yarış durumu: GET 404 dönmesin)


def _cfg(rid: str) -> dict:
    return {"configurable": {"thread_id": rid}}


def _exec(rid: str, inp: Any) -> None:
    try:
        GRAPH.invoke(inp, _cfg(rid))
        snap = GRAPH.get_state(_cfg(rid))
        if snap.interrupts:
            emit(rid, "paused", message="Kullanıcı onayı bekleniyor", interrupt=snap.interrupts[0].value)
        else:
            emit(rid, "completed", message="Şablon hazır")
    except Exception as e:  # hata çalıştırmaya yazılır, servis çökmez
        log.exception("run %s failed", rid)
        _errors[rid] = str(e)
        emit(rid, "failed", message=str(e))
    finally:
        _busy.discard(rid)
        _pending.pop(rid, None)


def _start(rid: str, inp: Any) -> None:
    _busy.add(rid)  # iş parçacığı başlamadan "running" görünsün (devam ettirme sonrası eski onay ekranı dönmesin)
    threading.Thread(target=_exec, args=(rid, inp), daemon=True).start()


def current(rid: str) -> RunResult:
    snap = GRAPH.get_state(_cfg(rid))
    if not snap.values:
        if rid in _pending:
            return _pending[rid]
        raise HTTPException(404, "Çalıştırma bulunamadı")
    r = RunResult.model_validate(snap.values["run"])
    if rid in _errors:
        r.status, r.error = "failed", _errors[rid]
    elif rid in _busy:
        r.status = "running"
    elif snap.interrupts:
        kind = snap.interrupts[0].value.get("type")
        r.status = "awaiting_damage_review" if kind == "damage_review" else "awaiting_scenario_selection"
    elif snap.next:
        r.status = "running"
    return r


def _resume_unfinished() -> None:
    """Agent yeniden başladığında yarıda kalmış (onay beklemeyen) çalıştırmaları son kontrol noktasından sürdür."""
    cp = GRAPH.checkpointer
    if cp is None or type(cp).__name__ == "InMemorySaver":
        return
    # önce kimlikleri topla: list() bağlantı kilidini tutar, içinde get_state çağırmak kilitlenir
    rids = list(dict.fromkeys(t.config["configurable"]["thread_id"] for t in cp.list(None)))
    for rid in rids:
        snap = GRAPH.get_state(_cfg(rid))
        if snap.next and not snap.interrupts:
            log.info("yarıda kalan çalıştırma sürdürülüyor: %s", rid)
            emit(rid, "started", message="Agent yeniden başladı; çalıştırma kaldığı yerden sürüyor")
            _start(rid, None)


from .privacy import status as privacy_status  # noqa: E402


@app.get("/health")
def health() -> dict:
    s = get_settings()
    k = get_knowledge()
    return {"ok": True, "llm_mode": s.llm_mode, "model_reasoning": s.model_reasoning, "materials": len(k.materials), "graph_nodes": len(k.nodes), "privacy_blur": privacy_status()}


@app.get("/knowledge/damage-types")
def damage_types(typology: str | None = None) -> list[dict]:
    return [{"id": n["id"], "label": n["label"]} for n in get_knowledge().damage_types(typology)]


@app.post("/runs")
def create_run(project: ProjectInput) -> dict:
    rid = str(uuid.uuid4())
    initial = RunResult(run_id=rid, project=project, status="running")
    _pending[rid] = initial
    emit(rid, "started", message="Analiz başladı")
    _start(rid, {"run": initial.model_dump(mode="json"), "round": 0})
    return {"run_id": rid}


@app.get("/runs/{rid}", response_model=RunResult)
def get_run(rid: str) -> RunResult:
    return current(rid)


@app.post("/runs/{rid}/damage-review")
def review_damages(rid: str, body: DamageReview) -> dict:
    if current(rid).status != "awaiting_damage_review":
        raise HTTPException(409, "Bu çalıştırma hasar onayı beklemiyor")
    _start(rid, Command(resume=body.model_dump(mode="json")))
    return {"ok": True}


@app.post("/runs/{rid}/scenario-selection")
def select_scenario(rid: str, body: ScenarioSelection) -> dict:
    if current(rid).status != "awaiting_scenario_selection":
        raise HTTPException(409, "Bu çalıştırma senaryo seçimi beklemiyor")
    _start(rid, Command(resume=body.model_dump(mode="json")))
    return {"ok": True}


@app.get("/runs/{rid}/events")
async def events(rid: str, after: int = -1) -> StreamingResponse:
    async def gen():  # noqa: ANN202
        seq = after + 1
        idle = 0
        while idle < 1200:  # ~10 dk boşta kalınca kapan
            evs = since(rid, seq)
            for ev in evs:
                seq = ev["seq"] + 1
                yield f"id: {ev['seq']}\nevent: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"
                if ev["type"] in ("completed", "failed"):
                    return
            idle = 0 if evs else idle + 1
            if not evs and idle % 30 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.5)

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/runs/{rid}/pdf")
def get_pdf(rid: str) -> FileResponse:
    r = current(rid)
    if not r.pdf_path:
        raise HTTPException(404, "PDF henüz üretilmedi")
    return FileResponse(r.pdf_path, media_type="application/pdf", filename=f"restora_{rid[:8]}.pdf")


@app.get("/runs/{rid}/pafta")
def get_pafta(rid: str) -> FileResponse:
    r = current(rid)
    if not r.pafta_path:
        raise HTTPException(404, "Pafta yok (hasar işaretli fotoğraf yok ya da akış bitmedi)")
    return FileResponse(r.pafta_path, media_type="application/pdf", filename=f"restora_pafta_{rid[:8]}.pdf")


@app.get("/runs/{rid}/overlay/{file_id}")
def get_overlay(rid: str, file_id: str) -> FileResponse:
    p = run_dir(rid) / f"overlay_{file_id}.png"
    if not p.exists():
        raise HTTPException(404, "Overlay yok")
    return FileResponse(p, media_type="image/png")


# ---------- rölöve üzerine işleme ----------
class RoloveLink(BaseModel):
    photo_file_id: str
    drawing_file_id: str
    photo_pts: list[tuple[float, float]] = Field(min_length=4, max_length=4)
    drawing_pts: list[tuple[float, float]] = Field(min_length=4, max_length=4)


class RoloveRequest(BaseModel):
    links: list[RoloveLink] = Field(min_length=1, max_length=20)


class AttachDrawings(BaseModel):
    files: list[InputFile] = Field(max_length=20)


def _attached(rid: str) -> list[InputFile]:
    """Analiz başladıktan sonra projeye eklenen DXF'ler (run_dir/drawings.json)."""
    p = run_dir(rid) / "drawings.json"
    if not p.exists():
        return []
    return [InputFile(**x) for x in json.loads(p.read_text(encoding="utf-8"))]


@app.post("/runs/{rid}/drawings")
def attach_drawings(rid: str, body: AttachDrawings) -> list[dict]:
    """API projenin güncel DXF listesini bildirir; analiz yeniden çalıştırılmadan rölöve işlemede kullanılır.
    Model çağrısı yok. Yalnız drawing_dxf kabul edilir; yol depolama içinde göreli olmalıdır."""
    current(rid)
    ok = [f for f in body.files if f.kind == "drawing_dxf" and not Path(f.path).is_absolute() and ".." not in Path(f.path).parts]
    (run_dir(rid)).mkdir(parents=True, exist_ok=True)
    (run_dir(rid) / "drawings.json").write_text(json.dumps([f.model_dump(mode="json") for f in ok], ensure_ascii=False), encoding="utf-8")
    known = {f.id: f for f in current(rid).project.files if f.kind == "drawing_dxf"}
    for f in ok:
        known.setdefault(f.id, f)
    return [{"id": f.id, "filename": f.filename} for f in known.values()]


def _drawing_file(r: RunResult, fid: str):  # noqa: ANN202
    f = next((x for x in [*r.project.files, *_attached(r.run_id)] if x.id == fid and x.kind == "drawing_dxf"), None)
    if f is None:
        raise HTTPException(404, "Bu çalıştırmada böyle bir DXF çizim yok")
    return f


def _preview(rid: str, r: RunResult, fid: str):  # noqa: ANN202
    from .nodes.intake import resolve  # noqa: PLC0415
    from .rolove import Extents, render_png  # noqa: PLC0415

    png = run_dir(rid) / f"drawing_{fid}.png"
    meta = png.with_suffix(".json")
    if png.exists() and meta.exists():
        return png, Extents(**json.loads(meta.read_text()))
    try:
        _, ext = render_png(resolve(_drawing_file(r, fid).path), png)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    meta.write_text(json.dumps(ext.__dict__))
    return png, ext


@app.get("/runs/{rid}/drawing/{fid}")
def drawing_preview(rid: str, fid: str) -> FileResponse:
    """DXF önizlemesi (PNG): mobilde dört köşe bu görüntü üzerinde işaretlenir."""
    png, _ = _preview(rid, current(rid), fid)
    return FileResponse(png, media_type="image/png")


@app.post("/runs/{rid}/rolove")
def make_rolove(rid: str, body: RoloveRequest) -> dict:
    from .nodes.intake import resolve  # noqa: PLC0415
    from .rolove import build  # noqa: PLC0415

    r = current(rid)
    if r.status != "completed":
        raise HTTPException(409, "Önce iki onay tamamlanmalı (senaryo seçilmiş olmalı)")
    links = [ln.model_dump() for ln in body.links]
    exts = {ln["drawing_file_id"]: _preview(rid, r, ln["drawing_file_id"])[1] for ln in links}
    try:
        res = build(r, links, resolve, run_dir(rid), exts, _attached(rid))
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    (run_dir(rid) / "rolove.json").write_text(json.dumps(res, ensure_ascii=False))
    return {fid: {"scale": v["scale"], "count": v["count"]} for fid, v in res.items()}


@app.get("/runs/{rid}/rolove/{fid}.{ext}")
def get_rolove(rid: str, fid: str, ext: str) -> FileResponse:
    if ext not in ("pdf", "dxf"):
        raise HTTPException(404, "pdf veya dxf")
    p = run_dir(rid) / f"rolove_{fid}.{ext}"
    if not p.exists():
        raise HTTPException(404, "Rölöve işlemesi henüz üretilmedi")
    mt = "application/pdf" if ext == "pdf" else "application/dxf"
    return FileResponse(p, media_type=mt, filename=f"restora_rolove_{fid[:8]}.{ext}")

