process.env.DB_TYPE = 'sqlite';
process.env.ADMIN_EMAIL = 'admin@restora.test';
process.env.ADMIN_PASSWORD = 'yonetici-parola-123';
process.env.ADMIN_NAME = 'Yönetici';
process.env.JWT_SECRET = 'test-secret-0123456789-0123456789-abcdef';
process.env.AGENT_TOKEN = 'ajan-anahtari';
process.env.STORAGE_DIR = require('path').join(require('os').tmpdir(), 'restora-api-test');

import { INestApplication } from '@nestjs/common';
import { Test } from '@nestjs/testing';
import request from 'supertest';
import { AgentClient } from '../src/agent/agent.client';
import { AppModule } from '../src/app.module';
import { configureApp } from '../src/main';

class FakeAgent {
  calls: { method: string; path: string; body?: any }[] = [];
  async request(method: string, path: string, body?: unknown) {
    this.calls.push({ method, path, body });
    if (method === 'POST' && path === '/runs') return { run_id: 'run-1' };
    if (path === '/runs/run-1') return { run_id: 'run-1', status: 'awaiting_damage_review', damages: [] };
    return { ok: true };
  }
  async raw() { return new Response('%PDF-1.4 fake', { headers: { 'content-type': 'application/pdf' } }); }
}

describe('RESTORA API', () => {
  let app: INestApplication;
  let pid = '';
  let fileId = '';
  const agent = new FakeAgent();

  beforeAll(async () => {
    const mod = await Test.createTestingModule({ imports: [AppModule] }).overrideProvider(AgentClient).useValue(agent).compile();
    app = mod.createNestApplication();
    configureApp(app);
    await app.init();
  });
  afterAll(() => app.close());

  it('giriş: token yoksa 401, yanlış parola 401, izleyici onaylayamaz', async () => {
    const s = request(app.getHttpServer());
    expect((await s.get('/health')).status).toBe(200); // herkese açık
    expect((await s.get('/projects')).status).toBe(401);
    expect((await s.post('/auth/login').send({ email: 'admin@restora.test', password: 'yanlis' })).status).toBe(401);
    const adm = await s.post('/auth/login').send({ email: 'ADMIN@restora.test', password: 'yonetici-parola-123' });
    expect(adm.status).toBe(200);
    const A = { Authorization: `Bearer ${adm.body.token}` };
    expect((await s.get('/auth/me').set(A)).body.role).toBe('admin');
    expect((await s.post('/auth/users').set(A).send({ email: 'izle@restora.test', name: 'İzleyici', password: 'kisa', role: 'izleyici' })).status).toBe(400);
    expect((await s.post('/auth/users').set(A).send({ email: 'izle@restora.test', name: 'İzleyici', password: 'izleyici-parola-1', role: 'izleyici' })).status).toBe(201);
    expect((await s.post('/auth/users').set(A).send({ email: 'mimar@restora.test', name: 'Mimar Ayşe', password: 'mimar-parola-12345', role: 'mimar' })).status).toBe(201);
    const iz = await s.post('/auth/login').send({ email: 'izle@restora.test', password: 'izleyici-parola-1' });
    const I = { Authorization: `Bearer ${iz.body.token}` };
    expect((await s.get('/projects').set(I)).status).toBe(200);
    expect((await s.post('/projects').set(I).send({ name: 'x', lat: 41, lon: 29 })).status).toBe(403);
    expect((await s.get('/auth/users').set(I)).status).toBe(403);
    expect((await s.get('/projects').set({ Authorization: 'Bearer sahte.token.degeri' })).status).toBe(401);
    // kullanıcı yönetimi: listele, kapat (giriş engellenir), aç, parola sıfırla; yönetici kendini kapatamaz
    const users = (await s.get('/auth/users').set(A)).body as { id: string; email: string }[];
    const izId = users.find((u) => u.email === 'izle@restora.test')!.id;
    const meId = users.find((u) => u.email === 'admin@restora.test')!.id;
    expect((await s.patch(`/auth/users/${izId}`).set(I).send({ active: false })).status).toBe(403);
    expect((await s.patch(`/auth/users/${izId}`).set(A).send({ active: false })).body.active).toBe(false);
    expect((await s.post('/auth/login').send({ email: 'izle@restora.test', password: 'izleyici-parola-1' })).status).toBe(401);
    expect((await s.get('/projects').set(I)).status).toBe(401); // eski oturum da hemen düşer
    expect((await s.patch(`/auth/users/${izId}`).set(A).send({ active: true, password: 'yeni-parola-123' })).status).toBe(200);
    expect((await s.post('/auth/login').send({ email: 'izle@restora.test', password: 'yeni-parola-123' })).status).toBe(200);
    expect((await s.patch(`/auth/users/${meId}`).set(A).send({ active: false })).status).toBe(400);
    expect((await s.patch(`/auth/users/${meId}`).set(A).send({ role: 'izleyici' })).status).toBe(400);
  });

  it('proje → dosya → çalıştırma → onay → iz kaydı (onaylayan oturumdan)', async () => {
    const raw = request(app.getHttpServer());
    const login = await raw.post('/auth/login').send({ email: 'mimar@restora.test', password: 'mimar-parola-12345' });
    const T = `Bearer ${login.body.token}`;
    const srv = app.getHttpServer();
    const s = {
      get: (u: string) => request(srv).get(u).set('Authorization', T),
      post: (u: string) => request(srv).post(u).set('Authorization', T),
    };
    const bad = await s.post('/projects').send({ name: 'x', lat: 200, lon: 0 });
    expect(bad.status).toBe(400);

    const p = await s.post('/projects').send({ name: 'Demo Han', lat: 41.01, lon: 28.97, targetUse: 'butik otel', typologyHint: 'kagir_anitsal', registrationGroup: 'II' });
    expect(p.status).toBe(201);
    pid = p.body.id;
    expect(p.body.id).toBeTruthy();

    const noFiles = await s.post(`/projects/${pid}/runs`);
    expect(noFiles.status).toBe(404);

    const up = await s.post(`/projects/${pid}/files`).field('kind', 'damage_photo').attach('files', Buffer.from('fakejpg'), 'cephe.jpg').attach('files', Buffer.from('x'), 'virus.exe');
    expect(up.status).toBe(201);
    expect(up.body).toHaveLength(1); // .exe reddedildi

    fileId = up.body[0].id;
    const file = await s.get(`/files/${fileId}`);
    expect(file.status).toBe(200);

    const run = await s.post(`/projects/${pid}/runs`);
    expect(run.status).toBe(201);
    const sent = agent.calls.find((c) => c.path === '/runs')!.body;
    expect(sent.files[0].path).toMatch(/^projects\//);
    expect(sent.registration.group).toBe('II');
    expect(sent.typology_hint).toBe('kagir_anitsal');
    expect(sent.files[0].kind).toBe('damage_photo');

    const got = await s.get('/runs/run-1');
    expect(got.body.status).toBe('awaiting_damage_review');

    const rev = await s.post('/runs/run-1/damage-review').send({ reviewer: 'Sahte Ad', edits: [{ id: 'D1', status: 'rejected' }] });
    expect(rev.status).toBe(201);
    const badSel = await s.post('/runs/run-1/scenario-selection').send({ reviewer: 'Mimar X', scenario_id: 'Z' });
    expect(badSel.status).toBe(400);
    const sel = await s.post('/runs/run-1/scenario-selection').send({ reviewer: 'Mimar X', scenario_id: 'B' });
    expect(sel.status).toBe(201);

    const pdf = await s.get('/runs/run-1/pdf');
    expect(pdf.status).toBe(200);
    expect(pdf.headers['content-type']).toContain('application/pdf');

    // Rölöve: dörtgen 4 noktalı olmalı, işlem iz kaydına düşer
    const q: [number, number][] = [[0, 1], [1, 1], [1, 0], [0, 0]];
    const badRol = await s.post('/runs/run-1/rolove').send({ links: [{ photo_file_id: 'f', drawing_file_id: 'd', photo_pts: q.slice(0, 3), drawing_pts: q }] });
    expect(badRol.status).toBe(400);
    const rol = await s.post('/runs/run-1/rolove').send({ links: [{ photo_file_id: 'f', drawing_file_id: 'd', photo_pts: q, drawing_pts: q }] });
    expect(rol.status).toBe(201);
    expect(agent.calls.find((c) => c.path === '/runs/run-1/rolove')!.body.links).toHaveLength(1);
    expect((await s.get('/runs/run-1/rolove/d.pdf')).status).toBe(200);
    // Projenin güncel DXF'leri agent'a bildirilir
    await s.post(`/projects/${pid}/files`).field('kind', 'drawing_dxf').attach('files', Buffer.from('0\nEOF\n'), 'cephe.dxf');
    await s.get('/runs/run-1/drawings');
    const att = agent.calls.find((c) => c.path === '/runs/run-1/drawings')!.body;
    expect(att.files.map((f: any) => [f.filename, f.kind])).toEqual([['cephe.dxf', 'drawing_dxf']]);
    expect((await s.get('/runs/run-1/rolove/..%2Fx.pdf')).status).toBe(404);

    const detail = await s.get(`/projects/${pid}`);
    const actions = detail.body.audit.map((a: any) => a.action);
    expect(actions).toEqual(['project_created', 'files_uploaded', 'run_started', 'damage_review', 'scenario_selected', 'rolove_islendi', 'files_uploaded']);
    expect(detail.body.audit.find((a: any) => a.action === 'scenario_selected').actor).toBe('Mimar Ayşe <mimar@restora.test>');
    expect(detail.body.audit.find((a: any) => a.action === 'damage_review').actor).toBe('Mimar Ayşe <mimar@restora.test>'); // istemcinin yazdığı ad yok sayıldı
    expect(agent.calls.find((c) => c.path === '/runs/run-1/damage-review')!.body.reviewer).toBe('Mimar Ayşe <mimar@restora.test>');
  });

  it('proje bazlı yetki: üye olmayan göremez, sahip üye ekler/çıkarır, yönetici hepsini görür', async () => {
    const srv = app.getHttpServer();
    const login = async (email: string, password: string) => `Bearer ${(await request(srv).post('/auth/login').send({ email, password })).body.token}`;
    const A = await login('admin@restora.test', 'yonetici-parola-123');
    await request(srv).post('/auth/users').set('Authorization', A).send({ email: 'mimar2@restora.test', name: 'Mimar Can', password: 'mimar2-parola-123', role: 'mimar' });
    const M1 = await login('mimar@restora.test', 'mimar-parola-12345'); // sahip
    const M2 = await login('mimar2@restora.test', 'mimar2-parola-123'); // yabancı
    const IZ = await login('izle@restora.test', 'yeni-parola-123');
    const as = (T: string) => ({
      get: (u: string) => request(srv).get(u).set('Authorization', T),
      post: (u: string) => request(srv).post(u).set('Authorization', T),
      del: (u: string) => request(srv).delete(u).set('Authorization', T),
    });

    // yabancı mimar: liste boş; proje, dosya, çalıştırma, PDF "yok"
    expect((await as(M2).get('/projects')).body).toEqual([]);
    expect((await as(M2).get(`/projects/${pid}`)).status).toBe(404);
    expect((await as(M2).get(`/files/${fileId}`)).status).toBe(404);
    expect((await as(M2).get('/runs/run-1')).status).toBe(404);
    expect((await as(M2).get('/runs/run-1/pdf')).status).toBe(404);
    expect((await as(M2).post(`/projects/${pid}/files`).field('kind', 'damage_photo').attach('files', Buffer.from('x'), 'a.jpg')).status).toBe(404);
    expect((await as(M2).post(`/projects/${pid}/runs`)).status).toBe(404);
    expect((await as(M2).post('/runs/run-1/scenario-selection').send({ scenario_id: 'A' })).status).toBe(404);

    // sahip görür; erişimi 'owner'
    const own = await as(M1).get(`/projects/${pid}`);
    expect(own.body.myAccess).toBe('owner');
    expect(own.body.members.map((m: any) => [m.email, m.role])).toEqual([['mimar@restora.test', 'owner']]);

    // üye ekleme: bilinmeyen e-posta 404, yabancı ekleyemez, sahip ekler, tekrar 409
    expect((await as(M1).post(`/projects/${pid}/members`).send({ email: 'yok@restora.test' })).status).toBe(404);
    expect((await as(M2).post(`/projects/${pid}/members`).send({ email: 'mimar2@restora.test' })).status).toBe(404);
    expect((await as(M1).post(`/projects/${pid}/members`).send({ email: 'IZLE@restora.test' })).status).toBe(201);
    expect((await as(M1).post(`/projects/${pid}/members`).send({ email: 'izle@restora.test' })).status).toBe(409);

    // izleyici üye: görür, ama yükleyemez/onaylayamaz/üye ekleyemez
    expect((await as(IZ).get('/projects')).body.map((p: any) => p.id)).toEqual([pid]);
    expect((await as(IZ).get(`/projects/${pid}`)).body.myAccess).toBe('member');
    expect((await as(IZ).get(`/files/${fileId}`)).status).toBe(200);
    expect((await as(IZ).post(`/projects/${pid}/files`).attach('files', Buffer.from('x'), 'a.jpg')).status).toBe(403);
    expect((await as(IZ).post(`/projects/${pid}/members`).send({ email: 'mimar2@restora.test' })).status).toBe(403);

    // sahip çıkarılamaz; üye çıkarılınca erişim hemen biter
    const ownerId = own.body.members[0].userId;
    expect((await as(A).del(`/projects/${pid}/members/${ownerId}`)).status).toBe(400);
    const izId = (await as(M1).get(`/projects/${pid}/members`)).body.find((m: any) => m.email === 'izle@restora.test').userId;
    expect((await as(M1).del(`/projects/${pid}/members/${izId}`)).status).toBe(200);
    expect((await as(IZ).get(`/projects/${pid}`)).status).toBe(404);

    // yönetici hepsini görür; iz kaydı üyelik değişikliklerini tutar
    const adm = await as(A).get(`/projects/${pid}`);
    expect(adm.body.myAccess).toBe('admin');
    const acts = adm.body.audit.map((a: any) => a.action);
    expect(acts.slice(-2)).toEqual(['member_added', 'member_removed']);
  });
});
