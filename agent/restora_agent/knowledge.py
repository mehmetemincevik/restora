"""data/ klasörünü yükler: katalog, bilgi grafiği, kaynaklar, tipolojiler, AFAD tablosu."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .config import get_settings


@dataclass
class Knowledge:
    materials: dict[str, dict]
    forbidden: dict[str, dict]
    sources: dict[str, dict]
    nodes: dict[str, dict]
    edges: list[tuple[str, str, str]]
    phases: dict[int, str]
    typologies: dict[str, dict]
    afad: list[dict]
    feasibility_bands: list[dict] = field(default_factory=list)
    hazard_ref: list[dict] = field(default_factory=list)
    _out: dict[tuple[str, str], list[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for a, rel, b in self.edges:
            self._out.setdefault((a, rel), []).append(b)

    # ---- grafik sorguları ----
    def out(self, node_id: str, rel: str) -> list[str]:
        return list(self._out.get((node_id, rel), []))

    def damage_types(self, typology: str | None = None) -> list[dict]:
        return [n for n in self.nodes.values() if n["type"] == "damage" and (typology is None or typology in n.get("typologies", []))]

    def label(self, node_id: str) -> str:
        if node_id in self.nodes:
            return self.nodes[node_id]["label"]
        if node_id in self.materials:
            return self.materials[node_id]["name_tr"]
        return node_id

    def materials_for(self, intervention_id: str, typology: str) -> list[dict]:
        mats = [self.materials[m] for m in self.out(intervention_id, "uses") if m in self.materials]
        return [m for m in mats if typology in m.get("typologies", [])]

    def sources_for(self, intervention_id: str) -> list[str]:
        return [s for s in self.out(intervention_id, "based_on") if s in self.sources]

    def nearest_afad(self, lat: float, lon: float, max_km: float = 10.0) -> dict | None:
        best, best_d = None, max_km
        for loc in self.afad:
            d = _haversine(lat, lon, loc["lat"], loc["lon"])
            if d <= best_d:
                best, best_d = loc, d
        return best

    def nearest_ref(self, lat: float, lon: float, max_km: float = 10.0) -> dict | None:
        best, best_d = None, max_km
        for loc in self.hazard_ref:
            d = _haversine(lat, lon, loc["lat"], loc["lon"])
            if d <= best_d and loc.get("pga") is not None:
                best, best_d = loc, d
        return best


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _read(base: Path, rel: str) -> dict:
    return json.loads((base / rel).read_text(encoding="utf-8"))


@lru_cache
def get_knowledge() -> Knowledge:
    base = get_settings().data_dir
    cat = _read(base, "catalog/materials.json")
    src = _read(base, "knowledge/sources.json")
    graph = _read(base, "graph/graph.json")
    typ = _read(base, "rules/typologies.json")
    afad = _read(base, "context/afad_hazard.json")
    fb = base / "rules/feasibility_bands.json"
    bands = _read(base, "rules/feasibility_bands.json")["bands"] if fb.exists() else []
    hr = base / "context/hazard_reference.json"
    href = _read(base, "context/hazard_reference.json")["locations"] if hr.exists() else []
    return Knowledge(
        materials={m["id"]: m for m in cat["materials"]},
        forbidden={f["id"]: f for f in cat["forbidden"]},
        sources={s["id"]: s for s in src["sources"]},
        nodes={n["id"]: n for n in graph["nodes"]},
        edges=[tuple(e) for e in graph["edges"]],
        phases={int(k): v for k, v in graph["_meta"]["phases"].items()},
        typologies=typ["typologies"],
        afad=afad["locations"],
        feasibility_bands=bands,
        hazard_ref=href,
    )
