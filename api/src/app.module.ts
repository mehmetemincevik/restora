import { Logger, Module } from '@nestjs/common';
import { APP_GUARD } from '@nestjs/core';
import { JwtModule } from '@nestjs/jwt';
import { randomBytes } from 'crypto';
import { AuthBootstrap, AuthController } from './auth/auth.controller';
import { AuthGuard } from './auth/auth.guard';
import { MIGRATIONS } from './migrations';
import { TypeOrmModule } from '@nestjs/typeorm';
import { ProjectAccessService } from './access/project-access.service';
import { AgentClient } from './agent/agent.client';
import { AuditService } from './audit/audit.service';
import { config } from './config';
import { ENTITIES } from './entities';
import { FilesController } from './files/files.controller';
import { KnowledgeController } from './knowledge/knowledge.controller';
import { ProjectsController } from './projects/projects.controller';
import { RunsController } from './runs/runs.controller';

const db =
  config.dbType === 'sqlite'
    ? // sql.js (WASM), native derleme gerektirmez; SQLITE_PATH verilirse dosyaya otomatik kaydeder
      TypeOrmModule.forRoot({
        type: 'sqljs',
        ...(process.env.SQLITE_PATH ? { location: process.env.SQLITE_PATH, autoSave: true } : {}),
        entities: ENTITIES,
        synchronize: true,
      })
    : // Postgres'te şema göçlerle yönetilir (synchronize kapalı); açılışta bekleyen göçler çalışır
      TypeOrmModule.forRoot({ type: 'postgres', url: config.databaseUrl, entities: ENTITIES, synchronize: false, migrations: MIGRATIONS, migrationsRun: true });

function jwtSecret(): string {
  if (config.jwtSecret.length >= 32) return config.jwtSecret;
  if (config.authMode === 'on') new Logger('Auth').warn('JWT_SECRET yok veya 32 karakterden kısa: geçici anahtar üretildi, API yeniden başlayınca oturumlar düşer.');
  return randomBytes(48).toString('hex');
}

@Module({
  imports: [db, TypeOrmModule.forFeature(ENTITIES), JwtModule.register({ secret: jwtSecret(), signOptions: { expiresIn: config.jwtTtl } })],
  controllers: [AuthController, ProjectsController, FilesController, RunsController, KnowledgeController],
  providers: [AgentClient, AuditService, ProjectAccessService, AuthBootstrap, { provide: APP_GUARD, useClass: AuthGuard }],
})
export class AppModule {}
