"""data/ klasöründeki JSON'ların tutarlılığını doğrular. Kullanım: python scripts/validate_data.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data"


def load(p: str) -> dict:
    return json.loads((ROOT / p).read_text(encoding="utf-8"))


def main() -> int:
    errors: list[str] = []
    cat = load("catalog/materials.json")
    src = load("knowledge/sources.json")
    graph = load("graph/graph.json")
    typ = load("rules/typologies.json")

    mat_ids = {m["id"] for m in cat["materials"]}
    forbid_ids = {f["id"] for f in cat["forbidden"]}
    src_ids = {s["id"] for s in src["sources"]}
    nodes = {n["id"]: n for n in graph["nodes"]}

    if len(mat_ids) != len(cat["materials"]):
        errors.append("materials: tekrar eden id")
    for f in cat["forbidden"]:
        for s in f["source_ids"]:
            if s not in src_ids:
                errors.append(f"forbidden {f['id']}: bilinmeyen kaynak {s}")

    expected = {
        "caused_by": ("damage", "cause"),
        "treated_by": ("damage", "intervention"),
        "addressed_by": ("cause", "intervention"),
        "requires": ("intervention", "intervention"),
    }
    for a, rel, b in graph["edges"]:
        if a not in nodes:
            errors.append(f"edge {a}-{rel}-{b}: bilinmeyen düğüm {a}")
            continue
        if rel in expected:
            ta, tb = expected[rel]
            if nodes[a]["type"] != ta or b not in nodes or nodes[b]["type"] != tb:
                errors.append(f"edge {a}-{rel}-{b}: tür uyumsuz")
        elif rel == "uses":
            if b not in mat_ids:
                errors.append(f"edge {a}-uses-{b}: katalogda yok")
        elif rel == "based_on":
            if b not in src_ids:
                errors.append(f"edge {a}-based_on-{b}: kaynak yok")
        else:
            errors.append(f"bilinmeyen kenar türü {rel}")

    for n in nodes.values():
        if n["type"] == "intervention":
            if not any(e[0] == n["id"] and e[1] == "based_on" for e in graph["edges"]):
                errors.append(f"{n['id']}: kaynaksız müdahale")

    for key, t in typ["typologies"].items():
        for d in t["typical_damages"] + t["mandatory_steps"]:
            if d not in nodes:
                errors.append(f"typology {key}: bilinmeyen düğüm {d}")
        for f in t["forbidden"]:
            if f not in forbid_ids:
                errors.append(f"typology {key}: bilinmeyen yasak {f}")

    for loc in load("context/hazard_reference.json")["locations"]:
        vals = [loc.get(f) for f in ("pga", "sa_0_2", "sa_1_0")]
        if any(v is not None and not (isinstance(v, (int, float)) and 0 < v < 5) for v in vals):
            errors.append(f"{loc.get('id')}: referans değerleri g cinsinden 0–5 arası sayı olmalı")
        if loc.get("pga") is not None and not loc.get("retrieved_on"):
            errors.append(f"{loc.get('id')}: değer girildi ama retrieved_on boş")
        if "AFAD" in str(loc.get("model", "")).upper():
            errors.append(f"{loc.get('id')}: referans dosyası AFAD değeri tutmaz")

    fb = load("rules/feasibility_bands.json")
    for b in fb["bands"]:
        tag = f"bant {b.get('typology')}/{b.get('scope')}"
        if b.get("typology") not in typ["typologies"] or b.get("scope") not in {"dar", "orta", "genis"}:
            errors.append(f"{tag}: bilinmeyen tipoloji veya kapsam")
        for fld in ("cost_try_per_m2", "duration_months"):
            v = b.get(fld)
            if v is not None and not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v) and 0 <= v[0] <= v[1]):
                errors.append(f"{tag}: {fld} [min, max] olmalı (min ≤ max)")
        if (b.get("cost_try_per_m2") or b.get("duration_months")) and not b.get("source"):
            errors.append(f"{tag}: değer girildi ama 'source' boş")

    for e in errors:
        print("HATA:", e)
    print(f"{len(mat_ids)} malzeme, {len(src_ids)} kaynak, {len(nodes)} düğüm, {len(graph['edges'])} kenar, {len(errors)} hata")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
