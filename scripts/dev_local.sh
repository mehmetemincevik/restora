#!/usr/bin/env bash
# Docker olmadan yerel çalıştırma: agent (8001) + API (3000, sqlite dosyası). Ctrl+C ile ikisi de durur.
# Ön koşul: agent için `pip install -e agent[dev]`, API için `cd api && npm install`.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/storage"
[ -f "$ROOT/agent/.env" ] || cp "$ROOT/agent/.env.example" "$ROOT/agent/.env"
# api/.env içinde ADMIN_EMAIL/ADMIN_PASSWORD/JWT_SECRET yoksa giriş yapılamaz (bkz. api/.env.example)
[ -f "$ROOT/api/.env" ] || { cp "$ROOT/api/.env.example" "$ROOT/api/.env"; echo "api/.env oluşturuldu: ADMIN_EMAIL, ADMIN_PASSWORD, JWT_SECRET doldurun"; }
(cd "$ROOT/agent" && uvicorn restora_agent.main:app --host 0.0.0.0 --port 8001) &
AGENT=$!
(cd "$ROOT/api" && npm run build >/dev/null && DB_TYPE=sqlite SQLITE_PATH="$ROOT/storage/restora.sqlite" STORAGE_DIR=../storage AGENT_URL=http://localhost:8001 node dist/main.js) &
API=$!
trap 'kill $AGENT $API 2>/dev/null' EXIT INT TERM
echo "agent :8001, api :3000. Telefon için: EXPO_PUBLIC_API_URL=http://<bilgisayar-IP>:3000"
wait
