import { Body, Controller, Get, NotFoundException, Param, ParseUUIDPipe, Post, Query, Req, Res } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import type { Request, Response } from 'express';
import * as fs from 'fs';
import * as path from 'path';
import { Readable } from 'stream';
import { Repository } from 'typeorm';
import { ProjectAccessService } from '../access/project-access.service';
import { AgentClient } from '../agent/agent.client';
import { AuditService } from '../audit/audit.service';
import { config } from '../config';
import { AuthUser, CurrentUser, Roles } from '../auth/auth.decorators';
import { DamageReviewDto, RoloveDto, ScenarioSelectionDto } from '../dto';
import { Project, ProjectFile, Run } from '../entities';

/** İz kaydında görünen ad: kullanıcı adı (e-posta). */
const actor = (u: AuthUser) => (u.email === 'dev@local' ? u.name : `${u.name} <${u.email}>`);

type AgentRun = { run_id: string; status: string; pdf_path?: string | null; [k: string]: unknown };

@Controller()
export class RunsController {
  constructor(
    @InjectRepository(Project) private readonly projects: Repository<Project>,
    @InjectRepository(ProjectFile) private readonly files: Repository<ProjectFile>,
    @InjectRepository(Run) private readonly runs: Repository<Run>,
    private readonly agent: AgentClient,
    private readonly audit: AuditService,
    private readonly access: ProjectAccessService,
  ) {}

  /** Projeyi agent'ın ProjectInput sözleşmesine çevirir (agent/restora_agent/schemas.py). */
  private async toProjectInput(p: Project) {
    const files = await this.files.find({ where: { projectId: p.id }, order: { createdAt: 'ASC' } });
    return {
      project_id: p.id,
      name: p.name,
      location: { lat: p.lat, lon: p.lon, label: p.locationLabel },
      registration: { registered: p.registered, group: p.registrationGroup, sit: p.sit },
      current_use: p.currentUse,
      target_use: p.targetUse,
      typology_hint: p.typologyHint,
      coastal: p.coastal,
      floor_area_m2: p.floorAreaM2 ?? null,
      files: files.map((f) => ({ id: f.id, path: f.path, filename: f.filename, mime: f.mime, kind: f.kind })),
    };
  }

  /** Çalıştırma, projesine erişimi olmayana "yok" görünür. */
  private async getRun(id: string, user: AuthUser) {
    const run = await this.runs.findOneBy({ id });
    if (!run || !(await this.access.accessOf(user, run.projectId))) throw new NotFoundException('Çalıştırma bulunamadı');
    return run;
  }

  @Roles('admin', 'mimar')
  @Post('projects/:id/runs')
  async start(@Param('id', ParseUUIDPipe) id: string, @CurrentUser() user: AuthUser) {
    await this.access.ensure(user, id);
    const p = await this.projects.findOneBy({ id });
    if (!p) throw new NotFoundException('Proje bulunamadı');
    const input = await this.toProjectInput(p);
    if (!input.files.length) throw new NotFoundException('Önce dosya yükleyin');
    const { run_id } = await this.agent.request<{ run_id: string }>('POST', '/runs', input);
    const run = await this.runs.save(this.runs.create({ id: run_id, projectId: id, status: 'running', result: null, pdfPath: null }));
    await this.audit.record(id, run_id, actor(user), 'run_started', { files: input.files.length });
    return run;
  }

  @Get('runs/:id')
  async get(@Param('id') id: string, @CurrentUser() user: AuthUser) {
    const run = await this.getRun(id, user);
    try {
      const r = await this.agent.request<AgentRun>('GET', `/runs/${id}`);
      run.status = r.status;
      run.result = r;
      await this.runs.save(run);
      return r;
    } catch (e) {
      if (run.result) return { ...run.result, _stale: true }; // agent yeniden başladıysa son bilinen durum
      throw e;
    }
  }

  /** Onaylayan adı istemcinin yazdığından değil oturumdan gelir (iz kaydı bütünlüğü). */
  @Roles('admin', 'mimar')
  @Post('runs/:id/damage-review')
  async review(@Param('id') id: string, @Body() dto: DamageReviewDto, @CurrentUser() user: AuthUser) {
    const run = await this.getRun(id, user);
    const body = { ...dto, reviewer: actor(user) };
    await this.audit.record(run.projectId, id, body.reviewer, 'damage_review', body);
    return this.agent.request('POST', `/runs/${id}/damage-review`, body);
  }

  @Roles('admin', 'mimar')
  @Post('runs/:id/scenario-selection')
  async select(@Param('id') id: string, @Body() dto: ScenarioSelectionDto, @CurrentUser() user: AuthUser) {
    const run = await this.getRun(id, user);
    const body = { ...dto, reviewer: actor(user) };
    await this.audit.record(run.projectId, id, body.reviewer, 'scenario_selected', body);
    return this.agent.request('POST', `/runs/${id}/scenario-selection`, body);
  }

  /** SSE vekili: agent olay akışını mobil istemciye aktarır. */
  @Get('runs/:id/events')
  async events(@Param('id') id: string, @CurrentUser() user: AuthUser, @Query('after') after: string | undefined, @Req() req: Request, @Res() res: Response) {
    await this.getRun(id, user);
    const upstream = await this.agent.raw(`/runs/${id}/events${after ? `?after=${encodeURIComponent(after)}` : ''}`);
    res.status(upstream.status);
    res.setHeader('Content-Type', 'text/event-stream');
    res.setHeader('Cache-Control', 'no-cache');
    res.setHeader('Connection', 'keep-alive');
    res.flushHeaders();
    if (!upstream.body) return res.end();
    const stream = Readable.fromWeb(upstream.body as never);
    req.on('close', () => stream.destroy());
    stream.pipe(res);
  }

  @Get('runs/:id/pdf')
  async pdf(@Param('id') id: string, @CurrentUser() user: AuthUser, @Res() res: Response) {
    const run = await this.getRun(id, user);
    await this.get(id, user).catch(() => undefined); // durumu agent'tan eşitle (liste ekranı eskimesin)
    const local = path.join(config.storageDir, 'runs', id, 'restora_sablon.pdf');
    if (fs.existsSync(local)) {
      if (!run.pdfPath) await this.runs.update(id, { pdfPath: path.posix.join('runs', id, 'restora_sablon.pdf') });
      res.setHeader('Content-Disposition', `inline; filename="restora_${id.slice(0, 8)}.pdf"`);
      return res.type('application/pdf').sendFile(local);
    }
    return this.pipe(await this.agent.raw(`/runs/${id}/pdf`), res);
  }

  @Get('runs/:id/pafta')
  async pafta(@Param('id') id: string, @CurrentUser() user: AuthUser, @Res() res: Response) {
    await this.getRun(id, user);
    const local = path.join(config.storageDir, 'runs', id, 'restora_pafta.pdf');
    if (fs.existsSync(local)) {
      res.setHeader('Content-Disposition', `inline; filename="restora_pafta_${id.slice(0, 8)}.pdf"`);
      return res.type('application/pdf').sendFile(local);
    }
    return this.pipe(await this.agent.raw(`/runs/${id}/pafta`), res);
  }

  @Get('runs/:id/overlay/:fileId')
  async overlay(@Param('id') id: string, @CurrentUser() user: AuthUser, @Param('fileId') fileId: string, @Res() res: Response) {
    await this.getRun(id, user);
    return this.pipe(await this.agent.raw(`/runs/${id}/overlay/${fileId}`), res);
  }

  /**
   * Projenin güncel DXF listesi. Analizden sonra yüklenen çizimler agent'a bildirilir; böylece rölöve işleme için
   * analizi (ve model kredisini) yeniden harcamak gerekmez.
   */
  @Get('runs/:id/drawings')
  async drawings(@Param('id') id: string, @CurrentUser() user: AuthUser) {
    const run = await this.getRun(id, user);
    const files = await this.files.find({ where: { projectId: run.projectId, kind: 'drawing_dxf' }, order: { createdAt: 'ASC' } });
    return this.agent.request<{ id: string; filename: string }[]>('POST', `/runs/${id}/drawings`, {
      files: files.map((f) => ({ id: f.id, path: f.path, filename: f.filename, mime: f.mime, kind: f.kind })),
    });
  }

  /** Nokta eşleme ekranı için DXF önizlemesi (PNG). */
  @Get('runs/:id/drawing/:fileId')
  async drawing(@Param('id') id: string, @CurrentUser() user: AuthUser, @Param('fileId') fileId: string, @Res() res: Response) {
    await this.getRun(id, user);
    return this.pipe(await this.agent.raw(`/runs/${id}/drawing/${encodeURIComponent(fileId)}`), res);
  }

  /** Hasarları ölçekli rölöve üzerine işler. TASLAK; müellif teyidi gerekir. */
  @Roles('admin', 'mimar')
  @Post('runs/:id/rolove')
  async rolove(@Param('id') id: string, @Body() dto: RoloveDto, @CurrentUser() user: AuthUser) {
    const run = await this.getRun(id, user);
    const out = await this.agent.request<Record<string, { scale: number | null; count: number }>>('POST', `/runs/${id}/rolove`, dto);
    await this.audit.record(run.projectId, id, actor(user), 'rolove_islendi', { links: dto.links.length, result: out });
    return out;
  }

  @Get('runs/:id/rolove/:file')
  async roloveFile(@Param('id') id: string, @CurrentUser() user: AuthUser, @Param('file') file: string, @Res() res: Response) {
    await this.getRun(id, user);
    const m = /^([\w-]+)\.(pdf|dxf)$/.exec(file);
    if (!m) throw new NotFoundException('Dosya bulunamadı');
    const up = await this.agent.raw(`/runs/${id}/rolove/${m[1]}.${m[2]}`);
    if (up.ok) res.setHeader('Content-Disposition', `${m[2] === 'pdf' ? 'inline' : 'attachment'}; filename="restora_rolove_${m[1].slice(0, 8)}.${m[2]}"`);
    return this.pipe(up, res);
  }

  private async pipe(upstream: globalThis.Response, res: Response) {
    res.status(upstream.status);
    const ct = upstream.headers.get('content-type');
    if (ct) res.setHeader('Content-Type', ct);
    res.send(Buffer.from(await upstream.arrayBuffer()));
  }
}
