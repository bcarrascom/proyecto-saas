# PROGRESO

## Fase actual: 0 — Esqueleto (rama `feature/esqueleto`)

### Hecho
- Estructura base: `pyproject.toml` (Python 3.12, uv), `.gitignore`, `.env.example`, `README.md`.
- `docker-compose.yml` con Postgres 16 (usuario/clave/BD: `app`/`app`/`fidelizacion`).
- App FastAPI mínima: `app/main.py`, `app/config.py`, `app/db.py`, `app/routers/salud.py` (`GET /health`).
- Alembic configurado: `alembic/env.py` toma la URL de `settings.database_url` y los metadatos de `Base`.
  Aún sin migraciones: los modelos llegan en la Fase 1.
- Test de `/health` en verde; `ruff` limpio.

- Verificación manual hecha (2026-11-02): `docker compose up -d --wait` deja Postgres 16 healthy,
  `alembic upgrade head` corre contra la BD real y `uvicorn` responde `200 {"estado":"ok"}` en `/health`.

### Pendiente
- Push y merge de `feature/esqueleto` a `main`. Siguiente: Fase 1 (`feature/dominio-y-bd`).

### Decisiones
- `CLAUDE.md` queda ignorado por git (decisión de Bruno): las instrucciones del proyecto son locales.
- Python 3.12 instalado con uv; el proyecto fija `requires-python = ">=3.12,<3.13"` para coincidir con producción.
- Dependencias mínimas por fase: las de wallets, auth y plantillas se agregan cuando se necesiten.
- `/health` no consulta la BD por ahora (solo confirma que el proceso responde).

### Notas
- pytest muestra un warning de Starlette sobre `httpx` (sugiere `httpx2`). No afecta; revisar al actualizar dependencias.
