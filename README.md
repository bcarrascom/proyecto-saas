# proyecto-saas

Plataforma de tarjetas de sellos digitales (Apple Wallet + Google Wallet) para negocios locales en Chile.

## Desarrollo local

Requisitos: Python 3.12, [uv](https://docs.astral.sh/uv/) y Docker.

```bash
uv sync --python 3.12          # crea .venv e instala dependencias
cp .env.example .env           # completar valores (ver abajo)
docker compose up -d           # Postgres local
uv run python -m alembic upgrade head
uv run python -m scripts.seed_demo --password <clave>   # "Barbería Demo" (opcional)
uv run python -m uvicorn app.main:app --reload --timeout-graceful-shutdown 2
uv run python -m pytest
uv run python -m ruff check . && uv run python -m ruff format --check .
```

> Se usa `uv run python -m <herramienta>` en vez de `uv run <herramienta>`: en algunos Windows los
> ejecutables de `.venv\Scripts` fallan con `uv trampoline failed to canonicalize script path`.

`--timeout-graceful-shutdown` evita que la recarga automática se cuelgue cuando hay pases abiertos
consultando el servidor.

### Páginas
| Ruta | Para quién |
|---|---|
| `/n/{slug}` | Cliente final: registro (se llega con el QR impreso en el local). Ej. `/n/barberia-demo` |
| `/p/{serial}` | Cliente final: su pase web |
| `/panel` | Cajero y dueño: login, escáner QR, búsqueda, sumar sello y canjear |
| `/dueno` | Solo dueño: métricas del negocio (`?periodo=7d`, `30d` o `todo`) y cumpleaños del mes |
| `/dueno/clientes` | Solo dueño: lista de clientes con contacto, sellos y última visita |
| `/health` | Chequeo de salud |

La raíz `/` redirige a `/panel` (los clientes finales entran por el QR del local a `/n/{slug}`).

Usuarios demo (creados por `seed_demo`): `barbero@barberia-demo.cl` (staff) y `dueno@barberia-demo.cl`
(dueño), con la clave de `--password` (si se omite, la genera y la muestra al terminar).

**Antes de una demo**, regenerar los datos: el historial se crea relativo al día en que se corre el script
(con días de antigüedad, "últimos 7 días" sale casi vacío) y `--reset` borra también los registros de prueba.
```bash
uv run python -m scripts.seed_demo --reset --password <clave>
```

### Probar desde el teléfono (túnel HTTPS)
La cámara del navegador **solo funciona con HTTPS**, así que el escáner del panel necesita un túnel
(por wifi local con `http://<IP-del-PC>:8000` se ven las páginas, pero el escáner no abre la cámara).

**Recomendado: Cloudflare (`cloudflared`)**, gratis, sin cuenta y sin página de aviso (funciona en Safari del iPhone).
1. Descargar el ejecutable una vez (o `winget install --id Cloudflare.cloudflared`, que pide permisos de administrador):
   ```powershell
   New-Item -ItemType Directory -Force "$env:USERPROFILE\herramientas" | Out-Null
   Invoke-WebRequest "https://github.com/cloudflare/cloudflared/releases/download/2026.11.2/cloudflared-windows-amd64.exe" -OutFile "$env:USERPROFILE\herramientas\cloudflared.exe"
   ```
2. Terminal 1: `uv run python -m uvicorn app.main:app --port 8000 --reload --timeout-graceful-shutdown 2`
3. Terminal 2: `& "$env:USERPROFILE\herramientas\cloudflared.exe" tunnel --url http://127.0.0.1:8000`.
   Muestra una URL `https://<algo>.trycloudflare.com` y queda esperando (dejarla abierta).
4. En `.env`, `BASE_URL=<esa URL>` y reiniciar uvicorn (el `.env` se lee al arrancar). **La URL cambia cada vez
   que se levanta el túnel.**
5. En el teléfono abrir `<esa URL>/panel`.

**Alternativa: ngrok.** URL fija, pero en el plan gratis muestra una página de aviso antes de la app que en
Safari del iPhone puede quedar en blanco (sí funciona en Android y en el PC).

1. Instalar ngrok (`winget install ngrok.ngrok`) y configurar el token de la cuenta:
   `ngrok config add-authtoken <token>`. Si `ngrok` no se reconoce, agregar al PATH la carpeta
   `%LOCALAPPDATA%\Microsoft\WinGet\Packages\Ngrok.Ngrok_...` y reiniciar VS Code.
2. En `.env`, `BASE_URL=https://<subdominio>.ngrok-free.dev` (la URL fija de la cuenta de ngrok).
   Se lee al arrancar: reiniciar uvicorn si cambia.
3. Terminal 1: `uv run python -m uvicorn app.main:app --port 8000 --reload --timeout-graceful-shutdown 2`
4. Terminal 2: `ngrok http 127.0.0.1:8000` (con `127.0.0.1` y no `8000` a secas: ngrok intenta `localhost`
   por IPv6 y uvicorn escucha solo en IPv4 → `ERR_NGROK_8012`).
5. En el teléfono abrir `https://<subdominio>.ngrok-free.dev/panel` (la primera vez, "Visit Site").

**Con un solo teléfono:** el PC hace de cliente y el teléfono de cajero. Abrir el pase en el PC
(`http://localhost:8000/p/<serial>`) y escanear la pantalla con el panel del teléfono.

### Scripts de administración
```bash
uv run python -m scripts.crear_negocio --slug barberia-juan --nombre "Barbería Juan" \
    --sellos 10 --premio "Corte gratis" --color-fondo "#1F2937" [--logo logo.png]
uv run python -m scripts.crear_usuario_negocio --negocio barberia-juan \
    --email juan@correo.cl --nombre "Juan" --rol dueno
uv run python -m scripts.seed_demo --reset
```

### Producción
`SECRET_KEY` es obligatoria con `ENV=production` (mínimo 32 caracteres; firma las cookies de sesión):
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```
