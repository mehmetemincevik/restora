/** Agent/restora_agent/schemas.py aynası. Alan silme/yeniden adlandırma üç paketi birlikte etkiler. */
export type Typology = 'kagir_anitsal' | 'ahsap_sivil';
export type FileKind = 'facade_photo' | 'detail_photo' | 'damage_photo' | 'drawing_dxf' | 'drawing_image' | 'drawing_pdf' | 'other';
export type RunStatus = 'running' | 'awaiting_damage_review' | 'awaiting_scenario_selection' | 'completed' | 'failed';
export type ScenarioId = 'A' | 'B' | 'C';
export type BBox = [number, number, number, number];

export interface Project {
  id: string; name: string; lat: number; lon: number; locationLabel: string | null;
  registered: boolean; registrationGroup: string | null; sit: string | null;
  currentUse: string | null; targetUse: string | null; typologyHint: Typology | null; coastal: boolean | null; floorAreaM2?: number | null;
  createdAt: string;
}
export interface ProjectFile { id: string; filename: string; mime: string | null; size: number; kind: FileKind | null }
export interface AuditEntry { id: string; actor: string; action: string; createdAt: string }
export interface ProjectDetail extends Project {
  files: ProjectFile[];
  runs: { id: string; status: RunStatus; createdAt: string }[];
  audit: AuditEntry[];
  /** Proje üyeliği */
  members?: ProjectMemberView[];
  myAccess?: 'admin' | 'owner' | 'member';
}
export interface ProjectMemberView { userId: string; role: 'owner' | 'member'; name: string; email: string; userRole: 'admin' | 'mimar' | 'izleyici' | null; active: boolean }

export interface Review { status: 'pending' | 'accepted' | 'rejected' | 'edited'; by?: string | null; note?: string | null }
export interface Damage {
  id: string; damage_type: string; label: string; file_id: string | null; bbox: BBox | null;
  severity: number; location_text: string | null; probable_causes: string[]; confidence: number;
  origin: 'model' | 'user' | 'rule'; review: Review;
}
export interface MaterialRef { id: string; name: string }
export interface Step {
  id: string; phase: number; intervention_id: string; action: string; addresses: string[];
  materials: MaterialRef[]; technique: string | null; roles: string[]; reversible: boolean;
  needs_kurul: boolean; needs_engineer: boolean; sources: string[];
}
export interface Violation { code: string; title?: string | null; message: string; severity: 'error' | 'warning'; step_id: string | null }
export interface Suggestion { text: string; material_text: string | null; mapped_material_id: string | null; accepted: boolean; reason: string | null }
export interface Scenario {
  id: ScenarioId; label: string; summary: string | null; steps: Step[]; suggestions: Suggestion[];
  principle_score: number; violations: Violation[];
}
export interface StructuralPriority { level: 'low' | 'medium' | 'high' | 'urgent'; reasons: string[]; policy_note: string }
export interface BuildingProfile {
  typology: Typology; building_type: string; period: string | null; style: string | null;
  structural_system: string | null; materials: string[]; elements: string[]; confidence: number; notes: string[];
}
export interface SiteContext {
  hazard: { source: string; pga_dd2: number | null; note: string | null; reference?: { model: string; pga: number | null; sa_0_2: number | null; sa_1_0: number | null } | null };
  climate: { source: string; frost_days_per_year: number | null; freeze_thaw_cycles_per_year: number | null; annual_precip_mm: number | null; note: string | null };
  notes: string[];
}
export interface Template {
  scenario_id: ScenarioId;
  phases: { order: number; name: string; steps: Step[] }[];
  new_needs: { need: string; approach: string; checks: string[] }[];
  compliance: Record<string, unknown> & { open_warnings: Violation[] };
  feasibility?: Feasibility | null;
  disclaimer: string;
}
export interface Feasibility {
  scope_class: 'dar' | 'orta' | 'genis'; scope_points: number; scope_reasons: string[]; step_count: number; phase_count: number;
  disciplines: string[]; kurul_steps: number; engineer_steps: number; irreversible_steps: number; lab_required: boolean;
  process_gates: string[]; floor_area_m2: number | null; cost_try_per_m2: [number, number] | null; cost_try_total: [number, number] | null;
  duration_months: [number, number] | null; band_source: string | null; note: string;
}
export interface RunResult {
  run_id: string; status: RunStatus;
  project: { name: string; target_use: string | null; files: { id: string; filename: string; kind: FileKind | null }[] };
  building_profile: BuildingProfile | null; damages: Damage[]; site_context: SiteContext | null;
  structural_priority: StructuralPriority | null; scenarios: Scenario[]; critic_rounds: number;
  template: Template | null; approval: { damages_approved: boolean; scenario_selected: ScenarioId | null };
  error: string | null; pafta_path?: string | null; _stale?: boolean;
}
export interface RunEvent { seq: number; type: string; node: string | null; title: string | null; message: string | null }

export interface DamageEdit { id: string; status: 'accepted' | 'rejected' | 'edited'; damage_type?: string; severity?: number; bbox?: BBox; note?: string }
export interface NewDamage { damage_type: string; file_id?: string; bbox?: BBox; severity?: number; location_text?: string }
