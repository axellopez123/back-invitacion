#!/bin/bash
# #!/bin/sh

# echo "Esperando a la base de datos..."

# while ! pg_isready -h db -U user; do
#   sleep 1
# done

# echo "Base de datos lista. Ejecutando migraciones..."

# alembic upgrade head

# echo "Iniciando FastAPI..."

# Asegurar dependencias en el entorno virtual si faltan en la imagen base
/opt/venv/bin/python -c "import requests, pgvector" 2>/dev/null || /opt/venv/bin/pip install --no-cache-dir requests pgvector

# Iniciar FastAPI
exec /opt/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8004 --reload


