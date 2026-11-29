"""RESTORA veri sözleşmesi. api/ ve mobile/src/types.ts bu dosyayı aynalar.

Alan EKLEMEK serbesttir. Alan SİLMEK / yeniden adlandırmak üç paketi kırar:
api, mobile ve bu dosya birlikte güncellenmeli ve docs/DECISIONS.md'ye yazılmalıdır.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Typology = Literal["kagir_anitsal", "ahsap_sivil"]
Origin = Literal["model", "user", "rule"]
FileKind = Literal["facade_photo", "detail_photo", "damage_photo", "drawing_dxf", "drawing_image", "drawing_pdf", "other"]
PriorityLevel = Literal["low", "medium", "high", "urgent"]
ReviewStatus = Literal["pending", "accepted", "rejected", "edited"]
ScenarioId = Literal["A", "B", "C"]


# ---------- girdi ----------
class Location(BaseModel):
    lat: float
    lon: float
    label: str | None = None


class Registration(BaseModel):
    registered: bool = True
    group: str | None = Field(None, description="Koruma grubu (ör. 'I', 'II'), kurul kararından")
    sit: str | None = Field(None, description="Sit durumu (ör. 'kentsel sit')")


class InputFile(BaseModel):
    id: str
    path: str = Field(description="Paylaşılan depolama içindeki yol (STORAGE_DIR'e göre göreli veya mutlak)")
    filename: str
    mime: str | None = None
    kind: FileKind | None = None


class ProjectInput(BaseModel):
    project_id: str
    name: str
    location: Location
    registration: Registration = Registration()
    current_use: str | None = None
    target_use: str | None = None
    typology_hint: Typology | None = None
    coastal: bool | None = None
    floor_area_m2: float | None = Field(None, gt=0, description="Toplam brüt alan (m²), ön fizibilite bandı için; opsiyonel")
    files: list[InputFile] = []


# ---------- analiz ----------
class DrawingSummary(BaseModel):
    file_id: str
    layers: list[str] = []
    extents_m: tuple[float, float] | None = Field(None, description="Çizim sınırları (genişlik, yükseklik) çizim biriminde")
    units: str | None = None
    entity_counts: dict[str, int] = {}
    texts: list[str] = Field(default_factory=list, description="Çizimdeki yazılar (ilk 50)")
    notes: list[str] = []


class BuildingProfile(BaseModel):
    typology: Typology
    building_type: str = Field(description="ör. han, hamam, cami, medrese, konut")
    period: str | None = None
    style: str | None = None
    structural_system: str | None = None
    materials: list[str] = []
    elements: list[str] = []
    confidence: float = Field(0.5, ge=0, le=1)
    notes: list[str] = []
    origin: Origin = "model"


class Review(BaseModel):
    status: ReviewStatus = "pending"
    by: str | None = None
    at: str | None = None
    note: str | None = None


class Damage(BaseModel):
    id: str
    damage_type: str = Field(description="Bilgi grafiğindeki DMG-* düğüm id'si")
    label: str
    file_id: str | None = None
    bbox: tuple[float, float, float, float] | None = Field(None, description="Normalize [x, y, w, h], 0–1")
    mask_ref: str | None = None
    severity: int = Field(2, ge=1, le=4)
    location_text: str | None = None
    probable_causes: list[str] = Field(default_factory=list, description="CAU-* id'leri")
    confidence: float = Field(0.5, ge=0, le=1)
    origin: Origin = "model"
    review: Review = Review()


class Hazard(BaseModel):
    source: str
    location_id: str | None = None
    pga_dd2: float | None = None
    ss_dd2: float | None = None
    s1_dd2: float | None = None
    note: str | None = None
    reference: "ReferenceHazard | None" = None


class ReferenceHazard(BaseModel):
    """Resmî OLMAYAN bölgesel model değeri. AFAD değeri yoksa bilgi amaçlı; TBDY tasarımı için kullanılmaz."""

    model: str
    location_id: str
    pga: float | None = None
    sa_0_2: float | None = None
    sa_1_0: float | None = None
    return_period_years: int = 475
    site: str = "kaya (referans)"
    license: str | None = None
    retrieved_on: str | None = None
    note: str = "Resmî değildir; TBDY 2018 için AFAD TDTH değerleri esastır. Yalnızca bilgi ve önceliklendirme amaçlıdır."


Hazard.model_rebuild()


class Climate(BaseModel):
    source: str
    period: str | None = None
    mean_tmin_c: float | None = None
    mean_tmax_c: float | None = None
    annual_precip_mm: float | None = None
    frost_days_per_year: float | None = None
    freeze_thaw_cycles_per_year: float | None = None
    note: str | None = None


class SiteContext(BaseModel):
    hazard: Hazard
    climate: Climate
    coastal: bool | None = None
    notes: list[str] = []


class StructuralPriority(BaseModel):
    level: PriorityLevel
    reasons: list[str] = []
    damage_ids: list[str] = []
    policy_note: str = (
        "RESTORA yapısal güvenlik beyanı veya hesap üretmez (R1). "
        "Yapısal değerlendirme inşaat mühendisine aittir."
    )


# ---------- senaryo ve şablon ----------
class MaterialRef(BaseModel):
    id: str = Field(description="data/catalog/materials.json id'si")
    name: str


class Step(BaseModel):
    id: str
    phase: int = Field(ge=1, le=7)
    intervention_id: str
    action: str
    addresses: list[str] = Field(default_factory=list, description="Damage id'leri")
    materials: list[MaterialRef] = []
    technique: str | None = None
    roles: list[str] = []
    reversible: bool = True
    needs_kurul: bool = False
    needs_engineer: bool = False
    sources: list[str] = Field(default_factory=list, description="data/knowledge/sources.json id'leri")
    origin: Origin = "rule"


class Suggestion(BaseModel):
    """Modelin serbest metin önerisi. Eleştirmen kataloğa eşler ya da reddeder."""

    text: str
    material_text: str | None = None
    mapped_material_id: str | None = None
    accepted: bool = False
    reason: str | None = None


class Violation(BaseModel):
    code: str
    title: str | None = Field(None, description="Kısa Türkçe başlık (ör. 'Yeni işlev ile mekânsal bütünlük')")
    message: str
    severity: Literal["error", "warning"] = "error"
    step_id: str | None = None


class Scenario(BaseModel):
    id: ScenarioId
    label: str
    summary: str | None = None
    steps: list[Step] = []
    suggestions: list[Suggestion] = []
    graph_paths: list[list[str]] = Field(default_factory=list, description="Kullanılan grafik yolları (hasar→neden/müdahale→malzeme)")
    principle_score: float = 0.0
    violations: list[Violation] = []


class PhaseBlock(BaseModel):
    order: int
    name: str
    steps: list[Step]


class NewNeed(BaseModel):
    need: str
    approach: str
    checks: list[str] = []


class ComplianceSummary(BaseModel):
    minimum_intervention: str
    reversibility: str
    compatibility: str
    distinguishability: str
    r1_structural_policy: str
    open_warnings: list[Violation] = []


class Feasibility(BaseModel):
    """Ön fizibilite göstergeleri. Maliyet/süre yalnızca data/rules/feasibility_bands.json doluysa verilir; aksi hâlde null."""

    scope_class: Literal["dar", "orta", "genis"]
    scope_points: int
    scope_reasons: list[str] = []
    step_count: int
    phase_count: int
    disciplines: list[str] = []
    kurul_steps: int = 0
    engineer_steps: int = 0
    irreversible_steps: int = 0
    lab_required: bool = False
    process_gates: list[str] = []
    floor_area_m2: float | None = None
    cost_try_per_m2: tuple[float, float] | None = None
    cost_try_total: tuple[float, float] | None = None
    duration_months: tuple[float, float] | None = None
    band_source: str | None = None
    note: str = (
        "Ön fizibilite göstergesidir; keşif, yaklaşık maliyet veya iş programı yerine geçmez. "
        "Bantlar uzman tarafından güncel birim fiyatlardan girilir."
    )


class Template(BaseModel):
    scenario_id: ScenarioId
    phases: list[PhaseBlock]
    new_needs: list[NewNeed] = []
    compliance: ComplianceSummary
    structural_priority: StructuralPriority
    sources: list[str] = []
    feasibility: Feasibility | None = None
    disclaimer: str = (
        "Bu belge bir öneridir. Uygulama için yetkili proje müellifi, inşaat mühendisi "
        "ve koruma bölge kurulu onayı gerekir."
    )


class Approval(BaseModel):
    damages_approved: bool = False
    damages_approved_by: str | None = None
    damages_approved_at: str | None = None
    scenario_selected: ScenarioId | None = None
    scenario_selected_by: str | None = None
    scenario_selected_at: str | None = None
    selection_note: str | None = None

    @property
    def final(self) -> bool:
        return self.damages_approved and self.scenario_selected is not None


# ---------- onay istekleri (API'den agent'a) ----------
class DamageEdit(BaseModel):
    id: str
    status: Literal["accepted", "rejected", "edited"]
    damage_type: str | None = None
    severity: int | None = Field(None, ge=1, le=4)
    bbox: tuple[float, float, float, float] | None = None
    note: str | None = None


class NewDamage(BaseModel):
    damage_type: str
    file_id: str | None = None
    bbox: tuple[float, float, float, float] | None = None
    severity: int = Field(2, ge=1, le=4)
    location_text: str | None = None
    note: str | None = None


class DamageReview(BaseModel):
    reviewer: str
    edits: list[DamageEdit] = []
    added: list[NewDamage] = []


class ScenarioSelection(BaseModel):
    reviewer: str
    scenario_id: ScenarioId
    note: str | None = None


# ---------- çıktı ----------
class RunResult(BaseModel):
    run_id: str
    project: ProjectInput
    status: Literal["running", "awaiting_damage_review", "awaiting_scenario_selection", "completed", "failed"]
    drawings: list[DrawingSummary] = []
    building_profile: BuildingProfile | None = None
    damages: list[Damage] = []
    site_context: SiteContext | None = None
    structural_priority: StructuralPriority | None = None
    scenarios: list[Scenario] = []
    critic_rounds: int = 0
    template: Template | None = None
    approval: Approval = Approval()
    pdf_path: str | None = None
    pafta_path: str | None = None
    representative_image_path: str | None = None
    error: str | None = None
