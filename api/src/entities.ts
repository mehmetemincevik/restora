import { Column, CreateDateColumn, Entity, Index, PrimaryColumn, PrimaryGeneratedColumn, UpdateDateColumn } from 'typeorm';

/** 'simple-json' hem Postgres hem sqlite (test) ile çalışır. */
@Entity('projects')
export class Project {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Column() name: string;
  @Column('float') lat: number;
  @Column('float') lon: number;
  @Column({ type: 'varchar', nullable: true }) locationLabel: string | null;
  @Column({ default: true }) registered: boolean;
  @Column({ type: 'varchar', nullable: true }) registrationGroup: string | null;
  @Column({ type: 'varchar', nullable: true }) sit: string | null;
  @Column({ type: 'varchar', nullable: true }) currentUse: string | null;
  @Column({ type: 'varchar', nullable: true }) targetUse: string | null;
  @Column({ type: 'varchar', nullable: true }) typologyHint: 'kagir_anitsal' | 'ahsap_sivil' | null;
  @Column({ type: 'boolean', nullable: true }) coastal: boolean | null;
  @Column({ type: 'float', nullable: true }) floorAreaM2: number | null;
  @CreateDateColumn() createdAt: Date;
  @UpdateDateColumn() updatedAt: Date;
}

@Entity('project_files')
export class ProjectFile {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Index() @Column() projectId: string;
  @Column() filename: string;
  @Column({ type: 'varchar', nullable: true }) mime: string | null;
  @Column('int') size: number;
  /** STORAGE_DIR'e göre göreli yol; agent aynı birimi görür. */
  @Column() path: string;
  @Column({ type: 'varchar', nullable: true }) kind: string | null;
  @CreateDateColumn() createdAt: Date;
}

@Entity('runs')
export class Run {
  /** Agent'ın run_id'si. */
  @PrimaryColumn() id: string;
  @Index() @Column() projectId: string;
  @Column() status: string;
  /** Agent'tan gelen son RunResult (agent yeniden başlarsa buradan okunur). */
  @Column({ type: 'simple-json', nullable: true }) result: Record<string, unknown> | null;
  @Column({ type: 'varchar', nullable: true }) pdfPath: string | null;
  @CreateDateColumn() createdAt: Date;
  @UpdateDateColumn() updatedAt: Date;
}

/** İz kaydı: kim, ne zaman, neyi onayladı/değiştirdi. */
@Entity('audit_log')
export class AuditLog {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Index() @Column() projectId: string;
  @Column({ type: 'varchar', nullable: true }) runId: string | null;
  @Column() actor: string;
  @Column() action: string;
  @Column({ type: 'simple-json', nullable: true }) payload: unknown;
  @CreateDateColumn() createdAt: Date;
}

export type Role = 'admin' | 'mimar' | 'izleyici';

/** Kullanıcı. Parola scrypt ile özetlenir; düz metin tutulmaz. */
@Entity('users')
export class User {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Index({ unique: true }) @Column() email: string;
  @Column() name: string;
  @Column() passwordHash: string;
  @Column({ type: 'varchar', default: 'mimar' }) role: Role;
  @Column({ default: true }) active: boolean;
  @CreateDateColumn() createdAt: Date;
}

export type ProjectRole = 'owner' | 'member';

/**
 * Proje üyeliği. Kapsamı üyelik, yeteneği genel rol belirler:
 * admin her projeyi görür; mimar/izleyici yalnız üyesi olduğu projeleri. Üye izleyiciyse yalnız okur.
 */
@Entity('project_members')
@Index(['projectId', 'userId'], { unique: true })
export class ProjectMember {
  @PrimaryGeneratedColumn('uuid') id: string;
  @Index() @Column() projectId: string;
  @Index() @Column() userId: string;
  @Column({ type: 'varchar', default: 'member' }) role: ProjectRole;
  @CreateDateColumn() createdAt: Date;
}

export const ENTITIES = [Project, ProjectFile, Run, AuditLog, User, ProjectMember];
