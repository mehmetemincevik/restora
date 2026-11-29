import { MigrationInterface, QueryRunner } from "typeorm";

export class Initial1795905903410 implements MigrationInterface {
    name = 'Initial1795905903410'

    public async up(queryRunner: QueryRunner): Promise<void> {
        await queryRunner.query(`CREATE TABLE "projects" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "name" character varying NOT NULL, "lat" double precision NOT NULL, "lon" double precision NOT NULL, "locationLabel" character varying, "registered" boolean NOT NULL DEFAULT true, "registrationGroup" character varying, "sit" character varying, "currentUse" character varying, "targetUse" character varying, "typologyHint" character varying, "coastal" boolean, "floorAreaM2" double precision, "createdAt" TIMESTAMP NOT NULL DEFAULT now(), "updatedAt" TIMESTAMP NOT NULL DEFAULT now(), CONSTRAINT "PK_6271df0a7aed1d6c0691ce6ac50" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE TABLE "project_files" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "projectId" character varying NOT NULL, "filename" character varying NOT NULL, "mime" character varying, "size" integer NOT NULL, "path" character varying NOT NULL, "kind" character varying, "createdAt" TIMESTAMP NOT NULL DEFAULT now(), CONSTRAINT "PK_ba9b1f07ba163e0e21f72f4e02b" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE INDEX "IDX_c5cabbbe2a2cf99b20f94eb94f" ON "project_files" ("projectId") `);
        await queryRunner.query(`CREATE TABLE "runs" ("id" character varying NOT NULL, "projectId" character varying NOT NULL, "status" character varying NOT NULL, "result" text, "pdfPath" character varying, "createdAt" TIMESTAMP NOT NULL DEFAULT now(), "updatedAt" TIMESTAMP NOT NULL DEFAULT now(), CONSTRAINT "PK_46d6a1e257c38ba58f1a3c30836" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE INDEX "IDX_7adfbd2736d6714533f8b30375" ON "runs" ("projectId") `);
        await queryRunner.query(`CREATE TABLE "audit_log" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "projectId" character varying NOT NULL, "runId" character varying, "actor" character varying NOT NULL, "action" character varying NOT NULL, "payload" text, "createdAt" TIMESTAMP NOT NULL DEFAULT now(), CONSTRAINT "PK_07fefa57f7f5ab8fc3f52b3ed0b" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE INDEX "IDX_6212cf36f15ef72f48a0df9134" ON "audit_log" ("projectId") `);
        await queryRunner.query(`CREATE TABLE "users" ("id" uuid NOT NULL DEFAULT uuid_generate_v4(), "email" character varying NOT NULL, "name" character varying NOT NULL, "passwordHash" character varying NOT NULL, "role" character varying NOT NULL DEFAULT 'mimar', "active" boolean NOT NULL DEFAULT true, "createdAt" TIMESTAMP NOT NULL DEFAULT now(), CONSTRAINT "PK_a3ffb1c0c8416b9fc6f907b7433" PRIMARY KEY ("id"))`);
        await queryRunner.query(`CREATE UNIQUE INDEX "IDX_97672ac88f789774dd47f7c8be" ON "users" ("email") `);
    }

    public async down(queryRunner: QueryRunner): Promise<void> {
        await queryRunner.query(`DROP INDEX "public"."IDX_97672ac88f789774dd47f7c8be"`);
        await queryRunner.query(`DROP TABLE "users"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_6212cf36f15ef72f48a0df9134"`);
        await queryRunner.query(`DROP TABLE "audit_log"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_7adfbd2736d6714533f8b30375"`);
        await queryRunner.query(`DROP TABLE "runs"`);
        await queryRunner.query(`DROP INDEX "public"."IDX_c5cabbbe2a2cf99b20f94eb94f"`);
        await queryRunner.query(`DROP TABLE "project_files"`);
        await queryRunner.query(`DROP TABLE "projects"`);
    }

}
