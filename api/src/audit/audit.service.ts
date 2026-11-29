import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { AuditLog } from '../entities';

@Injectable()
export class AuditService {
  constructor(@InjectRepository(AuditLog) private readonly repo: Repository<AuditLog>) {}

  record(projectId: string, runId: string | null, actor: string, action: string, payload?: unknown) {
    return this.repo.save(this.repo.create({ projectId, runId, actor, action, payload: payload ?? null }));
  }

  list(projectId: string) {
    return this.repo.find({ where: { projectId }, order: { createdAt: 'ASC' } });
  }
}
