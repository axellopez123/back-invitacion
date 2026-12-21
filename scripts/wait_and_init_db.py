"""
Espera a que PostgreSQL esté disponible y crea automáticamente la base de datos
objetivo (ej. `invitacion`) si aún no existe.

Uso:
    python -m scripts.wait_and_init_db
"""

import asyncio
import os
import re
import sys
from urllib.parse import unquote, urlparse

import asyncpg

from app.core.config import settings

VALID_DB_NAME_RE = re.compile(r"^[a-zA-Z0-9_]+$")


async def wait_and_create_database() -> None:
    db_url = os.getenv("DATABASE_URL") or settings.DATABASE_URL

    if db_url.startswith("sqlite"):
        print("[db-init] SQLite detectado; omitiendo verificación de PostgreSQL.")
        return

    # Normalize SQLAlchemy driver prefix for urlparse/asyncpg
    normalized = db_url.replace("postgresql+asyncpg://", "postgresql://", 1).replace(
        "postgres://", "postgresql://", 1
    )
    parsed = urlparse(normalized)
    host = parsed.hostname or settings.POSTGRES_SERVER
    port = parsed.port or settings.POSTGRES_PORT
    user = unquote(parsed.username or settings.POSTGRES_USER)
    password = unquote(parsed.password or settings.POSTGRES_PASSWORD)
    target_db = (parsed.path or "").lstrip("/") or settings.POSTGRES_DB

    if not VALID_DB_NAME_RE.match(target_db):
        print(f"[db-init] Nombre de base de datos no válido: {target_db}", file=sys.stderr)
        sys.exit(1)

    max_attempts = int(os.getenv("DB_WAIT_MAX_ATTEMPTS", "30"))
    delay_seconds = float(os.getenv("DB_WAIT_DELAY_SECONDS", "2"))

    print(f"[db-init] Esperando a PostgreSQL en {host}:{port} (BD objetivo: '{target_db}')...")

    conn = None
    last_error = None
    for attempt in range(1, max_attempts + 1):
        try:
            conn = await asyncpg.connect(
                host=host,
                port=port,
                user=user,
                password=password,
                database="postgres",
                timeout=5,
            )
            break
        except Exception as exc:
            last_error = exc
            print(f"[db-init] Intento {attempt}/{max_attempts}: PostgreSQL no listo ({exc})")
            await asyncio.sleep(delay_seconds)

    if conn is None:
        print(
            f"[db-init] ERROR: No se pudo conectar a PostgreSQL en {host}:{port}: {last_error}",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1",
            target_db,
        )
        if not exists:
            print(f"[db-init] Creando base de datos '{target_db}'...")
            await conn.execute(f'CREATE DATABASE "{target_db}"')
            print(f"[db-init] Base de datos '{target_db}' creada correctamente.")
        else:
            print(f"[db-init] Base de datos '{target_db}' ya existe.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(wait_and_create_database())
