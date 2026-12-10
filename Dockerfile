# Imagen de producción (Railway). La base trae la zona horaria del sistema (America/Santiago),
# verificado en la Fase 3: si se cambia la imagen base, revisar que la siga trayendo.
FROM python:3.12-slim

# uv copiado de su imagen oficial, con la misma versión que se usa en desarrollo.
COPY --from=ghcr.io/astral-sh/uv:0.11.16 /uv /usr/local/bin/uv

ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Primero solo las dependencias: esta capa se reutiliza mientras no cambie el uv.lock.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# El código (lo que excluye .dockerignore no entra: secretos, tests, .venv, .git).
COPY . .

# Sin privilegios de root dentro del contenedor.
RUN useradd --create-home --uid 1000 app
USER app

# Railway define PORT. --host '' abre un socket IPv4 y otro IPv6: el healthcheck de Railway
# llega por IPv6 y el tráfico público por IPv4 (con 0.0.0.0 falla el healthcheck; con :: Python
# escucha solo IPv6). --proxy-headers: Railway termina el HTTPS y reenvía la petición; así la app
# ve el esquema y la IP reales. Solo el proxy de Railway llega al contenedor.
CMD ["sh", "-c", "exec uvicorn app.main:app --host '' --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'"]
