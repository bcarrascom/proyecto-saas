# PROGRESO

## Estado: Fase 1 terminada (rama `feature/dominio-bd`). Siguiente: Fase 2 — producto visual.

---

## Fase 0 — Esqueleto ✅ (mergeada en `main`, PR #1)
- `pyproject.toml` (Python 3.12, uv), `.gitignore`, `.env.example`, `README.md`.
- `docker-compose.yml` con Postgres 16 (`app`/`app`/`fidelizacion`).
- FastAPI mínima con `GET /health`; Alembic toma la URL de `settings.database_url`.
- Verificada el 2026-11-02: Postgres healthy, `alembic upgrade head` y `/health` → 200.

## Fase 1 — Dominio, BD y datos demo ✅
### Hecho
- **Modelos** (`app/models.py`) y migración `0001`: negocios, usuarios_negocio, clientes, transacciones,
  apple_registros, apple_logs. Integridad en la BD con CHECKs (teléfono o correo, colores `#RRGGBB`, roles,
  tipos, sellos no negativos, `cantidad <> 0`). Migración probada en ambos sentidos; `alembic check` sin diferencias.
- **Servicio de sellos** (`app/services/sellos.py`): `sumar_sello` y `canjear` con `SELECT ... FOR UPDATE`,
  cooldown, tope, forzado como `ajuste`, aislamiento entre negocios. Errores con mensajes listos para el panel.
  `_notificar_cambio` queda vacío, llamado después del commit (se conecta en Fases 4 y 5).
- **Scripts CLI** (`uv run python -m scripts.<nombre>`): `crear_negocio` (crear o `--actualizar`, `--logo` PNG),
  `crear_usuario_negocio` (contraseña por `getpass`, hash argon2 en `app/auth.py`).
- **Seed demo** (`scripts/seed_demo.py`): "Barbería Demo", 80 clientes, ~90 días de historial vía el servicio real.
- **Tests**: 42 en verde. BD `fidelizacion_test` creada automáticamente en el mismo contenedor.

### Decisiones (y por qué)
- **Cumpleaños en 3 columnas** (`cumple_dia`, `cumple_mes`, `cumple_anio` NULL) en vez de `fecha_nacimiento DATE`:
  un DATE exige año y la spec permite guardar solo día y mes. "Cumpleaños del mes" es `cumple_mes = X`.
  La validez real de la fecha (ej. 31/02) se valida en Python al registrar (Fase 2).
- **Métricas con ajustes**: "Total de visitas" = `sello` + `ajuste` con `cantidad > 0`. "Sellos forzados" se
  muestra aparte como control antifraude (quién fuerza sellos queda en `usuario_negocio_id`).
- **`cantidad` = cambio en `sellos_actuales`** (sello +1, canje −N, ajuste ±N). Invariante testeado:
  la suma de `cantidad` de un cliente es igual a sus `sellos_actuales`.
- **Forzar solo genera `ajuste` si había cooldown**; si no, queda como `sello` normal (no infla la métrica).
  Un ajuste también reinicia el cooldown.
- **Borrar un cliente borra su historial** (`ON DELETE CASCADE`), por el derecho a eliminación (sección 14).
  Borrar un usuario del panel conserva el historial (`SET NULL`).
- **El servicio hace el commit**, para garantizar que el aviso a las wallets va siempre después.
- **Un usuario de otro negocio recibe "Cliente no encontrado"**, para no revelar que el cliente existe.
- **`tipo` y `rol` como texto + CHECK**, no ENUM de Postgres: agregar valores es más simple.
- **Tests de concurrencia deterministas**: el fixture `ventana_de_carrera` pausa tras cada lectura que decide
  una regla. Comprobado: sin `FOR UPDATE` ambos tests fallan siempre; con el lock pasan siempre.
- **Clave de usuarios demo aleatoria** (o `--password`): el demo estará en una URL pública desde la Fase 3.
- **Dependencia nueva**: `argon2-cffi` (en el stack; `passlib` está sin mantenimiento).

### Notas para fases siguientes
- **Zona horaria**: las métricas por día deben agrupar con `AT TIME ZONE 'America/Santiago'`.
  Nunca usar un offset escrito como `'-03'`: Postgres lo interpreta con signo invertido (POSIX) y además
  ignora el cambio de horario verano/invierno.
- El redimensionado del logo (icon/logo @2x/@3x para Apple) queda para la Fase 5a; hoy `--logo` solo copia el PNG.
- La validación de teléfono (formato chileno) y de fecha de cumpleaños va en el formulario de registro (Fase 2).
- pytest muestra un warning de Starlette sobre `httpx` (sugiere `httpx2`). No afecta; revisar al actualizar.

### Verificación manual pendiente (Bruno)
- Crear un usuario con `crear_usuario_negocio` (el ingreso de contraseña por teclado no se pudo automatizar).
- Opcional: revisar los datos demo (`docker compose exec postgres psql -U app -d fidelizacion`).
