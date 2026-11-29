import { ForbiddenException, Injectable, Logger, NotFoundException, OnApplicationBootstrap } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { In, Repository } from 'typeorm';
import type { AuthUser } from '../auth/auth.decorators';
import { AuditLog, Project, ProjectMember, ProjectRole, User } from '../entities';

export type Access = 'admin' | ProjectRole;

/**
 * Proje bazlı yetki. Üye olmayan kullanıcıya proje "yok" (404) görünür; varlığı da sızmaz.
 * Yazma yeteneği genel rolden gelir (@Roles), proje kapsamı buradan.
 */
@Injectable()
export class ProjectAccessService implements OnApplicationBootstrap {
  private readonly log = new Logger('ProjeYetkisi');
  constructor(
    @InjectRepository(ProjectMember) private readonly members: Repository<ProjectMember>,
    @InjectRepository(Project) private readonly projects: Repository<Project>,
    @InjectRepository(AuditLog) private readonly audit: Repository<AuditLog>,
    @InjectRepository(User) private readonly users: Repository<User>,
  ) {}

  /** Kullanıcının projedeki erişimi; yoksa null. */
  async accessOf(user: AuthUser, projectId: string): Promise<Access | null> {
    if (user.role === 'admin') return 'admin';
    const m = await this.members.findOneBy({ projectId, userId: user.id });
    return m ? m.role : null;
  }

  /** Erişim yoksa 404. `owner` istenirse sahip veya yönetici olmalı (403). */
  async ensure(user: AuthUser, projectId: string, need: 'read' | 'owner' = 'read'): Promise<Access> {
    const a = await this.accessOf(user, projectId);
    if (!a) throw new NotFoundException('Proje bulunamadı');
    if (need === 'owner' && a === 'member') throw new ForbiddenException('Bu işlemi yalnız proje sahibi veya yönetici yapabilir');
    return a;
  }

  /** Yönetici için null (hepsi), diğerleri için üye olunan proje kimlikleri. */
  async visibleIds(user: AuthUser): Promise<string[] | null> {
    if (user.role === 'admin') return null;
    return (await this.members.find({ where: { userId: user.id }, select: ['projectId'] })).map((m) => m.projectId);
  }

  addOwner(projectId: string, userId: string) {
    return this.members.save(this.members.create({ projectId, userId, role: 'owner' }));
  }

  /**
   * Üyelik tablosundan önceki projeler: sahibi yoksa iz kaydındaki `project_created` satırının e-postasından sahip atanır.
   * Eşleşme yoksa proje yalnız yöneticiye görünür (yönetici üye ekleyebilir).
   */
  async onApplicationBootstrap() {
    const all = await this.projects.find({ select: ['id'] });
    if (!all.length) return;
    const owned = new Set((await this.members.find({ where: { projectId: In(all.map((p) => p.id)), role: 'owner' } })).map((m) => m.projectId));
    const orphans = all.filter((p) => !owned.has(p.id));
    if (!orphans.length) return;
    const users = await this.users.find({ select: ['id', 'email'] });
    let n = 0;
    for (const p of orphans) {
      const created = await this.audit.findOne({ where: { projectId: p.id, action: 'project_created' }, order: { createdAt: 'ASC' } });
      const email = /<([^>]+)>$/.exec(created?.actor ?? '')?.[1]?.toLowerCase();
      const u = email && users.find((x) => x.email === email);
      if (u) { await this.addOwner(p.id, u.id); n++; }
    }
    this.log.log(`Sahipsiz ${orphans.length} eski projeden ${n} tanesine iz kaydından sahip atandı; kalanlar yalnız yöneticiye görünür.`);
  }
}
