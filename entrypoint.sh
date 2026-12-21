#!/usr/bin/env bash
set -euo pipefail

echo "[entrypoint] Verificando conexión y base de datos PostgreSQL..."
/opt/venv/bin/python -m scripts.wait_and_init_db

echo "[entrypoint] Aplicando migraciones de Alembic..."
/opt/venv/bin/alembic upgrade head

echo "[entrypoint] Verificando carga inicial (admin, configuración y familias base)..."
/opt/venv/bin/python -m scripts.seed

PORT="${PORT:-8004}"
echo "[entrypoint] Iniciando FastAPI (Invitación Boda API) en puerto ${PORT}..."
exec /opt/venv/bin/uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT}" \
  --proxy-headers \
  --forwarded-allow-ips="*"
