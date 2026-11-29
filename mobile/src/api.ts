import { File } from 'expo-file-system';
import { authHeaders, getSettings, Session, setSession } from './settings';
import type { ProjectMemberView, DamageEdit, FileKind, NewDamage, Project, ProjectDetail, ProjectFile, RunResult, ScenarioId } from './types';

export type Role = 'admin' | 'mimar' | 'izleyici';
export interface RoloveLink { photo_file_id: string; drawing_file_id: string; photo_pts: [number, number][]; drawing_pts: [number, number][] }
export interface ManagedUser { id: string; email: string; name: string; role: Role; active: boolean }

/** Mobil yalnızca NestJS API'ye konuşur. */
const base = () => getSettings().apiUrl.replace(/\/$/, '');

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...authHeaders(), ...(init.headers as Record<string, string>) };
  if (init.body && typeof init.body === 'string') headers['content-type'] = 'application/json';
  const res = await fetch(`${base()}${path}`, { ...init, headers });
  if (res.status === 401 && path !== '/auth/login') {
    setSession(null); // oturum düştü, giriş ekranına dön
    throw new Error('Oturum gerekli veya süresi doldu; yeniden giriş yapın.');
  }
  if (!res.ok) {
    let msg = `${res.status}`;
    try { const j = await res.json(); msg = Array.isArray(j.message) ? j.message.join(', ') : j.message ?? msg; } catch { /* düz hata */ }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export const api = {
  base,
  health: () => req<{ ok: boolean; auth?: 'on' | 'off'; agent: { llm_mode?: string } | null }>('/health'),
  login: async (email: string, password: string) => {
    const s = await req<Session>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) });
    setSession(s);
    return s;
  },
  logout: () => setSession(null),
  listUsers: () => req<ManagedUser[]>('/auth/users'),
  createUser: (b: { email: string; name: string; password: string; role: Role }) => req<ManagedUser>('/auth/users', { method: 'POST', body: JSON.stringify(b) }),
  updateUser: (id: string, b: { role?: Role; active?: boolean; password?: string }) => req<ManagedUser>(`/auth/users/${id}`, { method: 'PATCH', body: JSON.stringify(b) }),
  /** Görsel kaynağı: Image bileşeni başlıklarla istesin diye. */
  fileSource: (fileId: string) => ({ uri: `${base()}/files/${fileId}`, headers: authHeaders() }),
  listProjects: () => req<Project[]>('/projects'),
  getProject: (id: string) => req<ProjectDetail>(`/projects/${id}`),
  createProject: (body: Partial<Project>) => req<Project>('/projects', { method: 'POST', body: JSON.stringify(body) }),
  /** Proje üyeleri (ekleme/çıkarma yalnız sahip veya yönetici). */
  addMember: (projectId: string, email: string) => req<ProjectMemberView[]>(`/projects/${projectId}/members`, { method: 'POST', body: JSON.stringify({ email }) }),
  removeMember: (projectId: string, userId: string) => req<ProjectMemberView[]>(`/projects/${projectId}/members/${userId}`, { method: 'DELETE' }),
  /** `names` verilirse dosya bu adla gönderilir (Android seçicisi uzantıyı düşürebiliyor; API uzantıya bakar). */
  upload: (projectId: string, uris: string[], kind: FileKind, names?: string[]) => {
    const form = new FormData();
    form.append('kind', kind);
    uris.forEach((uri, i) => {
      const file = new File(uri);
      // expo/fetch FormData'sı { uri, name } nesnesini kabul etmez ("Unsupported FormDataPart"); `name` + `bytes()` taşıyan
      // nesne kabul edilir; içerik aynı dosyadan, ad düzeltilmiş adla gider.
      if (names?.[i]) form.append('files', { name: names[i], type: 'application/octet-stream', bytes: () => file.bytes() } as unknown as Blob);
      else form.append('files', file as unknown as Blob);
    });
    return req<ProjectFile[]>(`/projects/${projectId}/files`, { method: 'POST', body: form });
  },
  fileUrl: (fileId: string) => `${base()}/files/${fileId}`,
  startRun: (projectId: string) => req<{ id: string }>(`/projects/${projectId}/runs`, { method: 'POST' }),
  getRun: (runId: string) => req<RunResult>(`/runs/${runId}`),
  damageTypes: (typology?: string) => req<{ id: string; label: string }[]>(`/knowledge/damage-types${typology ? `?typology=${typology}` : ''}`),
  reviewDamages: (runId: string, edits: DamageEdit[], added: NewDamage[]) =>
    req(`/runs/${runId}/damage-review`, { method: 'POST', body: JSON.stringify({ edits, added }) }),
  selectScenario: (runId: string, scenario_id: ScenarioId, note?: string) =>
    req(`/runs/${runId}/scenario-selection`, { method: 'POST', body: JSON.stringify({ scenario_id, note }) }),
  pdfUrl: (runId: string) => `${base()}/runs/${runId}/pdf`,
  paftaUrl: (runId: string) => `${base()}/runs/${runId}/pafta`,
  /** Ölçekli rölöve üzerine işleme. */
  drawingSource: (runId: string, fileId: string) => ({ uri: `${base()}/runs/${runId}/drawing/${fileId}`, headers: authHeaders() }),
  /** Projenin güncel DXF'leri (analizden sonra yüklenenler dahil). */
  runDrawings: (runId: string) => req<{ id: string; filename: string }[]>(`/runs/${runId}/drawings`),
  makeRolove: (runId: string, links: RoloveLink[]) =>
    req<Record<string, { scale: number | null; count: number }>>(`/runs/${runId}/rolove`, { method: 'POST', body: JSON.stringify({ links }) }),
  roloveUrl: (runId: string, fileId: string, ext: 'pdf' | 'dxf') => `${base()}/runs/${runId}/rolove/${fileId}.${ext}`,
  eventsUrl: (runId: string, after = -1) => `${base()}/runs/${runId}/events?after=${after}`,
};
