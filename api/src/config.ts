import * as fs from 'fs';
import * as path from 'path';

/** api/.env varsa yükler; süreç ortamındaki değerler önceliklidir (agent/config.py ile aynı davranış). */
(function loadDotenv() {
  const f = path.resolve(__dirname, '..', '.env');
  if (!fs.existsSync(f)) return;
  for (const line of fs.readFileSync(f, 'utf8').split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/);
    if (!m || line.trimStart().startsWith('#')) continue;
    const v = m[2].replace(/^(['"])(.*)\1$/, '$2');
    if (process.env[m[1]] === undefined && v !== '') process.env[m[1]] = v;
  }
})();

/** Ortam değişkenleri. Göreli yollar api/ klasörüne göre çözülür. */
export const config = {
  port: Number(process.env.PORT ?? 3000),
  dbType: (process.env.DB_TYPE ?? 'postgres') as 'postgres' | 'sqlite',
  databaseUrl: process.env.DATABASE_URL ?? 'postgres://restora:restora@localhost:5432/restora',
  agentUrl: (process.env.AGENT_URL ?? 'http://localhost:8001').replace(/\/$/, ''),
  storageDir: path.resolve(__dirname, '..', process.env.STORAGE_DIR ?? '../storage'),
  publicBaseUrl: process.env.PUBLIC_BASE_URL ?? 'http://localhost:3000',
  /** 'on' (varsayılan) | 'off' (yalnız yerel geliştirme; onaylayan adı x-user başlığından gelir). */
  authMode: (process.env.AUTH_MODE ?? 'on') === 'off' ? 'off' : 'on',
  jwtSecret: process.env.JWT_SECRET ?? '',
  jwtTtl: process.env.JWT_TTL ?? '12h',
  adminEmail: process.env.ADMIN_EMAIL ?? '',
  adminPassword: process.env.ADMIN_PASSWORD ?? '',
  adminName: process.env.ADMIN_NAME ?? 'Yönetici',
  /** API → agent paylaşılan anahtar (agent'ta AGENT_TOKEN ile aynı olmalı). Boşsa gönderilmez. */
  agentToken: process.env.AGENT_TOKEN ?? '',
};
