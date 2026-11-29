from restora_agent.critic import check, forbidden_hit, map_suggestion
from restora_agent.knowledge import get_knowledge
from restora_agent.schemas import Scenario, Step, StructuralPriority, Suggestion


def test_forbidden_terms():
    assert forbidden_hit("Çimento katkılı harç") == "FORBID-CEMENT-MORTAR"
    assert forbidden_hit("akrilik boya") == "FORBID-ACRYLIC-PAINT"
    assert forbidden_hit("kireç esaslı sıva") is None


def test_suggestion_mapping(storage):
    k = get_knowledge()
    s = map_suggestion(k, Suggestion(text="x", material_text="kireç esaslı nefes alan sıva"), "kagir_anitsal")
    assert s.accepted and s.mapped_material_id == "MAT-LIME-PLASTER"
    s = map_suggestion(k, Suggestion(text="x", material_text="çimento katkılı tamir harcı"), "kagir_anitsal")
    assert not s.accepted and s.reason.startswith("Yasak")
    s = map_suggestion(k, Suggestion(text="x", material_text="uzay çağı nano kaplama"), "kagir_anitsal")
    assert not s.accepted


def test_r1_safety_statement_caught(storage, project):
    k = get_knowledge()
    sc = Scenario(id="B", label="t", summary="Yapı güvenlidir, güçlendirme gerekmez.",
                  steps=[Step(id="B-S1.1", phase=1, intervention_id="INT-DOC-LAB", action="a", sources=["SRC-VENICE-ART9"], technique="Duvar 2.5 MPa taşır")])
    _, v = check(k, project, "kagir_anitsal", sc, StructuralPriority(level="high"))
    codes = {x.code for x in v}
    assert "R1_GUVENLIK_BEYANI" in codes
    assert "R1_MUHENDIS_YOK" in codes
    assert "ZORUNLU_ADIM_EKSIK" in codes


def test_removal_of_cement_is_not_violation(storage, project):
    k = get_knowledge()
    sc = Scenario(id="B", label="t", steps=[
        Step(id="B-S1.1", phase=1, intervention_id="INT-DOC-LAB", action="Belgeleme", sources=["SRC-VENICE-ART9"]),
        Step(id="B-S1.2", phase=1, intervention_id="INT-ENGINEER", action="Mühendis", sources=["SRC-RESTORA-R1"]),
        Step(id="B-S7.1", phase=7, intervention_id="INT-MAINTENANCE-PLAN", action="Bakım", sources=["SRC-ICOMOS2003-MONITOR"]),
        Step(id="B-S3.1", phase=3, intervention_id="INT-REMOVE-CEMENT", action="Çimento esaslı sıvaların sökülmesi", sources=["SRC-ICOMOS2003-COMPAT"]),
        Step(id="B-S5.1", phase=5, intervention_id="INT-REPOINT", action="Derz", technique="Çimento harcı ile derz doldurulur", sources=["SRC-ICOMOS2003-COMPAT"]),
    ])
    _, v = check(k, project, "kagir_anitsal", sc, StructuralPriority(level="low"))
    bad = [x for x in v if x.code == "YASAK_MALZEME"]
    assert [x.step_id for x in bad] == ["B-S5.1"]
