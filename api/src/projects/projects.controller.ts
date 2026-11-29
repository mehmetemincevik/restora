import { BadRequestException, Body, ConflictException, Controller, Delete, Get, NotFoundException, Param, ParseUUIDPipe, Post, UploadedFiles, UseInterceptors } from '@nestjs/common';
import { FilesInterceptor } from '@nestjs/platform-express';
import { InjectRepository } from '@nestjs/typeorm';
import * as crypto from 'crypto';
import * as fs from 'fs';
import * as path from 'path';
import { In, Repository } from 'typeorm';
import { ProjectAccessService } from '../access/project-access.service';
import { AuditService } from '../audit/audit.service';
import { AuthUser, CurrentUser, Roles } from '../auth/auth.decorators';
import { config } from '../config';
import { AddMemberDto, CreateProjectDto } from '../dto';
import { Project, ProjectFile, ProjectMember, Run, User } from '../entities';

const actor = (u: AuthUser) => (u.email === 'dev@local' ? u.name : `${u.name} <${u.email}>`);

const MAX_FILE = 40 * 1024 * 1024;
const ALLOWED = /\.(jpe?g|png|webp|heic|dxf|pdf)$/i;
const KINDS = ['facade_photo', 'detail_photo', 'damage_photo', 'drawing_dxf', 'drawing_image', 'drawing_pdf', 'other'];

@Controller('projects')
export class ProjectsController {
  constructor(
    @InjectRepository(Project) private readonly projects: Repository<Project>,
    @InjectRepository(ProjectFile) private readonly files: Repository<ProjectFile>,
    @InjectRepository(Run) private readonly runs: Repository<Run>,
    @InjectRepository(ProjectMember) private readonly members: Repository<ProjectMember>,
    @InjectRepository(User) private readonly users: Repository<User>,
    private readonly audit: AuditService,
    private readonly access: ProjectAccessService,
  ) {}

  @Roles('admin', 'mimar')
  @Post()
  async create(@Body() dto: CreateProjectDto, @CurrentUser() user: AuthUser) {
    const p = await this.projects.save(this.projects.create({ ...dto, registered: dto.registered ?? true }));
    if (user.id !== 'dev') await this.access.addOwner(p.id, user.id); // oluşturan sahip olur
    await this.audit.record(p.id, null, actor(user), 'project_created', dto);
    return p;
  }

  /** Yönetici hepsini, diğerleri yalnız üyesi olduğu projeleri görür. */
  @Get()
  async list(@CurrentUser() user: AuthUser) {
    const ids = await this.access.visibleIds(user);
    if (ids && !ids.length) return [];
    return this.projects.find({ where: ids ? { id: In(ids) } : {}, order: { createdAt: 'DESC' } });
  }

  @Get(':id')
  async get(@Param('id', ParseUUIDPipe) id: string, @CurrentUser() user: AuthUser) {
    const myAccess = await this.access.ensure(user, id);
    const p = await this.projects.findOneBy({ id });
    if (!p) throw new NotFoundException('Proje bulunamadı');
    const [files, runs, audit, members] = await Promise.all([
      this.files.find({ where: { projectId: id }, order: { createdAt: 'ASC' } }),
      this.runs.find({ where: { projectId: id }, order: { createdAt: 'DESC' }, select: ['id', 'status', 'createdAt', 'updatedAt'] }),
      this.audit.list(id),
      this.memberList(id),
    ]);
    return { ...p, files, runs, audit, members, myAccess };
  }

  private async memberList(projectId: string) {
    const ms = await this.members.find({ where: { projectId }, order: { createdAt: 'ASC' } });
    const us = ms.length ? await this.users.find({ where: { id: In(ms.map((m) => m.userId)) } }) : [];
    return ms.map((m) => {
      const u = us.find((x) => x.id === m.userId);
      return { userId: m.userId, role: m.role, name: u?.name ?? '?', email: u?.email ?? '?', userRole: u?.role ?? null, active: u?.active ?? false };
    });
  }

  @Get(':id/members')
  async listMembers(@Param('id', ParseUUIDPipe) id: string, @CurrentUser() user: AuthUser) {
    await this.access.ensure(user, id);
    return this.memberList(id);
  }

  /** Üye ekleme: yalnız proje sahibi veya yönetici; kullanıcı e-postayla bulunur (kullanıcı listesi sızmaz). */
  @Post(':id/members')
  async addMember(@Param('id', ParseUUIDPipe) id: string, @Body() dto: AddMemberDto, @CurrentUser() user: AuthUser) {
    await this.access.ensure(user, id, 'owner');
    const u = await this.users.findOneBy({ email: dto.email.toLowerCase() });
    if (!u || !u.active) throw new NotFoundException('Bu e-postayla etkin bir kullanıcı yok');
    if (await this.members.findOneBy({ projectId: id, userId: u.id })) throw new ConflictException('Kullanıcı zaten üye');
    await this.members.save(this.members.create({ projectId: id, userId: u.id, role: 'member' }));
    await this.audit.record(id, null, actor(user), 'member_added', { email: u.email, role: u.role });
    return this.memberList(id);
  }

  @Delete(':id/members/:userId')
  async removeMember(@Param('id', ParseUUIDPipe) id: string, @Param('userId', ParseUUIDPipe) userId: string, @CurrentUser() user: AuthUser) {
    await this.access.ensure(user, id, 'owner');
    const m = await this.members.findOneBy({ projectId: id, userId });
    if (!m) throw new NotFoundException('Üye bulunamadı');
    if (m.role === 'owner') throw new BadRequestException('Proje sahibi çıkarılamaz');
    await this.members.delete({ id: m.id });
    const u = await this.users.findOneBy({ id: userId });
    await this.audit.record(id, null, actor(user), 'member_removed', { email: u?.email ?? userId });
    return this.memberList(id);
  }

  @Roles('admin', 'mimar')
  @Post(':id/files')
  @UseInterceptors(FilesInterceptor('files', 30, { limits: { fileSize: MAX_FILE } }))
  async upload(@Param('id', ParseUUIDPipe) id: string, @UploadedFiles() uploaded: Express.Multer.File[], @CurrentUser() user: AuthUser, @Body('kind') kind?: string) {
    if (kind && !KINDS.includes(kind)) throw new BadRequestException(`Geçersiz dosya türü: ${kind}`);
    await this.access.ensure(user, id);
    const p = await this.projects.findOneBy({ id });
    if (!p) throw new NotFoundException('Proje bulunamadı');
    const dir = path.join(config.storageDir, 'projects', id);
    fs.mkdirSync(dir, { recursive: true });
    const saved: ProjectFile[] = [];
    for (const f of uploaded ?? []) {
      const name = Buffer.from(f.originalname, 'latin1').toString('utf8');
      if (!ALLOWED.test(name)) continue;
      const safe = name.replace(/[^\w.\-çğıöşüÇĞİÖŞÜ]/g, '_');
      const rel = path.posix.join('projects', id, `${crypto.randomUUID().slice(0, 8)}_${safe}`);
      fs.writeFileSync(path.join(config.storageDir, rel), f.buffer);
      saved.push(await this.files.save(this.files.create({ projectId: id, filename: name, mime: f.mimetype, size: f.size, path: rel, kind: kind ?? null })));
    }
    await this.audit.record(id, null, actor(user), 'files_uploaded', saved.map((s) => s.filename));
    return saved;
  }
}
