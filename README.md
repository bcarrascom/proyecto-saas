# proyecto-saas

Plataforma de tarjetas de sellos digitales (Apple Wallet + Google Wallet) para negocios locales en Chile.

## Desarrollo local

Requisitos: Python 3.12, [uv](https://docs.astral.sh/uv/) y Docker.

```bash
uv sync --python 3.12          # crea .venv e instala dependencias
cp .env.example .env           # completar valores
docker compose up -d           # Postgres local
uv run alembic upgrade head
uv run python -m scripts.seed_demo   # datos de "Barbería Demo" (opcional)
uv run uvicorn app.main:app --reload --timeout-graceful-shutdown 2
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

### Ver la app desde el teléfono
Con el teléfono en el mismo wifi que el PC, levantar el servidor escuchando en la red local:

```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --timeout-graceful-shutdown 2
```

y abrir `http://<IP-del-PC>:8000/n/barberia-demo` (la IP sale con `ipconfig`). En Windows, aceptar el aviso
del firewall para redes privadas. `--timeout-graceful-shutdown` evita que la recarga automática se cuelgue
cuando hay pases abiertos consultando el servidor.

### Scripts de administración
```bash
uv run python -m scripts.crear_negocio --slug barberia-juan --nombre "Barbería Juan" \
    --sellos 10 --premio "Corte gratis" --color-fondo "#1F2937" [--logo logo.png]
uv run python -m scripts.crear_usuario_negocio --negocio barberia-juan \
    --email juan@correo.cl --nombre "Juan" --rol dueno
uv run python -m scripts.seed_demo --reset
```
