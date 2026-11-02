# proyecto-saas

Plataforma de tarjetas de sellos digitales (Apple Wallet + Google Wallet) para negocios locales en Chile.

## Desarrollo local

Requisitos: Python 3.12, [uv](https://docs.astral.sh/uv/) y Docker.

```bash
uv sync --python 3.12          # crea .venv e instala dependencias
cp .env.example .env           # completar valores
docker compose up -d           # Postgres local
uv run uvicorn app.main:app --reload
uv run pytest
uv run ruff check . && uv run ruff format --check .
```
