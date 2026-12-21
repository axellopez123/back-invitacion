FROM python:3.12-slim

WORKDIR /app

# Entorno virtual aislado fuera de /app (sobrevive si se monta /app como volumen)
ENV VIRTUAL_ENV=/opt/venv
RUN python -m venv $VIRTUAL_ENV
ENV PATH="$VIRTUAL_ENV/bin:$PATH"
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH="/app"

# Instala dependencias primero (aprovecha caché de Docker)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copia el código del proyecto
COPY . .

# Asegura directorio de media para canciones subidas y formato LF en entrypoint.sh
RUN mkdir -p /app/storage/media/audio \
    && sed -i 's/\r$//' /app/entrypoint.sh \
    && chmod +x /app/entrypoint.sh

EXPOSE 8004

CMD ["bash", "/app/entrypoint.sh"]
