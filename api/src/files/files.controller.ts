import { Controller, Get, NotFoundException, Param, ParseUUIDPipe, Res } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import type { Response } from 'express';
import * as path from 'path';
import { Repository } from 'typeorm';
import { ProjectAccessService } from '../access/project-access.service';
import { AuthUser, CurrentUser } from '../auth/auth.decorators';
import { config } from '../config';
import { ProjectFile } from '../entities';

@Controller('files')
export class FilesController {
  constructor(@InjectRepository(ProjectFile) private readonly files: Repository<ProjectFile>, private readonly access: ProjectAccessService) {}

  @Get(':id')
  async get(@Param('id', ParseUUIDPipe) id: string, @CurrentUser() user: AuthUser, @Res() res: Response) {
    const f = await this.files.findOneBy({ id });
    if (!f) throw new NotFoundException('Dosya bulunamadı');
    if (!(await this.access.accessOf(user, f.projectId))) throw new NotFoundException('Dosya bulunamadı');
    res.type(f.mime ?? 'application/octet-stream');
    res.sendFile(path.join(config.storageDir, f.path));
  }
}
