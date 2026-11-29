import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
os.environ["LLM_MODE"] = "mock"
os.environ["DATA_DIR"] = str(ROOT / "data")


@pytest.fixture(scope="session")
def storage(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("storage")
    os.environ["STORAGE_DIR"] = str(d)
    from restora_agent.config import get_settings

    get_settings.cache_clear()
    from PIL import Image, ImageDraw

    for name, color in (("cephe.jpg", (190, 170, 140)), ("hasar_detay.jpg", (160, 150, 130))):
        im = Image.new("RGB", (1200, 800), color)
        dr = ImageDraw.Draw(im)
        dr.rectangle([0, 560, 1200, 800], fill=(120, 110, 95))
        dr.line([(760, 80), (780, 440)], fill=(40, 40, 40), width=6)
        im.save(d / name)
    import ezdxf

    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 6
    doc.layers.add("DUVAR")
    doc.layers.add("ACIKLIK")
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (24, 0), (24, 12), (0, 12)], close=True, dxfattribs={"layer": "DUVAR"})
    msp.add_text("ZEMIN KAT PLANI", dxfattribs={"layer": "DUVAR"}).set_placement((1, 13))
    doc.saveas(d / "rolove_plan.dxf")
    return d


@pytest.fixture
def project(storage):
    from restora_agent.schemas import InputFile, Location, ProjectInput, Registration

    return ProjectInput(
        project_id="p1", name="Demo Han", location=Location(lat=41.0105, lon=28.9680, label="İstanbul / Fatih"),
        registration=Registration(registered=True, group="II", sit="kentsel sit"), current_use="boş", target_use="butik otel",
        typology_hint="kagir_anitsal", coastal=False,
        files=[InputFile(id="f1", path="cephe.jpg", filename="cephe.jpg"), InputFile(id="f2", path="hasar_detay.jpg", filename="hasar_detay.jpg"),
               InputFile(id="f3", path="rolove_plan.dxf", filename="rolove_plan.dxf")],
    )
