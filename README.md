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
| `/panel` | Cajero y dueño: login, escáner QR, búsqueda, sumar sello (eligiendo el servicio) y canjear. Con `ver_historial`, la ficha muestra los últimos movimientos del cliente |
| `/dueno` | Dueño y administrador (permiso `ver_metricas`): métricas del negocio (`?periodo=7d`, `30d` o `todo`) y cumpleaños del mes |
| `/dueno/clientes` | Dueño y administrador (permiso `ver_metricas`): lista de clientes con contacto, sellos y última visita |
| `/dueno/servicios` | Dueño y administrador (permiso `editar_servicios`): lista de servicios que el cajero elige al sellar (agregar, renombrar, ordenar, desactivar) |
| `/health` | Chequeo de salud |

La raíz `/` redirige a `/panel` (los clientes finales entran por el QR del local a `/n/{slug}`).

Usuarios demo (creados por `seed_demo`, uno por rol): `barbero@barberia-demo.cl` (empleado),
`encargado@barberia-demo.cl` (administrador) y `dueno@barberia-demo.cl` (dueño), los tres con la clave de
`--password` (si se omite, la genera y la muestra al terminar).

### Roles y permisos
Tres roles con jerarquía: **empleado < administrador < dueño** (cada uno tiene todo lo del anterior).
El código pregunta por permisos, no por roles (`app/permisos.py`). Valores por defecto:

| Permiso | Desde |
|---|---|
| `sumar_sello`, `forzar_sello`, `canjear` | empleado |
| `ver_contacto_completo`, `ver_metricas`, `ver_historial`, `editar_servicios` | administrador |
| `gestionar_usuarios` | dueño (fijo: no se puede cambiar por negocio) |

Cada negocio puede cambiar desde qué rol vale un permiso (se guarda en `negocios.permisos`):
```bash
uv run python -m scripts.crear_negocio --slug barberia-juan --actualizar \
    --permiso forzar_sello=administrador --permiso canjear=administrador
```
Volver a poner el rol por defecto (ej. `--permiso forzar_sello=empleado`) quita el ajuste.

### Servicios por sello
Cada negocio puede tener una lista plana de servicios (sin precios). Si la tiene, el cajero ve un botón
por servicio en vez de "+1 sello" (un solo toque) y un botón "Otro servicio" que suma el sello sin
clasificar. Al forzar un sello se elige el servicio en un selector. Sin lista, todo funciona como antes.
Los servicios no se borran: se desactivan, y el historial conserva su nombre. Las métricas muestran
"Visitas por servicio" en el período elegido.

**Antes de una demo**, regenerar los datos: el historial se crea relativo al día en que se corre el script
(con días de antigüedad, "últimos 7 días" sale casi vacío) y `--reset` borra también los registros de prueba.
```bash
uv run python -m scripts.seed_demo --reset --password <clave>
```
Para un pitch con la URL de producción, seguir [PITCH.md](PITCH.md).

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
    --sellos 10 --premio "Corte gratis" --color-fondo "#1F2937" [--logo logo.png] \
    [--servicio "Corte" --servicio "Barba"]      # repetir el comando no duplica servicios
uv run python -m scripts.crear_usuario_negocio --negocio barberia-juan \
    --email juan@correo.cl --nombre "Juan" --rol dueno     # empleado | administrador | dueno
uv run python -m scripts.seed_demo --reset
```

## Producción (Railway)

URL: `https://proyecto-saas-production-31cc57a5.up.railway.app`. Cada merge a `main` se despliega solo.

### Cómo está configurado
Railway construye el `Dockerfile` de la raíz. La configuración vive en el dashboard (no en `railway.toml`:
Railway ya no lo aplica en servicios nuevos). Para rehacerla desde cero:

1. **Proyecto** → "Deploy from GitHub repo" con este repo. La GitHub App de Railway, con acceso solo a este repo.
2. **Postgres**: "+ Create" → Database → PostgreSQL, en el mismo proyecto.
3. **Variables** del servicio web:
   | Variable | Valor |
   |---|---|
   | `ENV` | `production` |
   | `SECRET_KEY` | generada con `python -c "import secrets; print(secrets.token_urlsafe(48))"` (obligatoria en producción, mínimo 32 caracteres; firma las cookies de sesión) |
   | `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` (referencia; Railway pone el valor. La app convierte `postgresql://` a `postgresql+psycopg://`) |
   | `BASE_URL` | la URL pública, con `https://` y sin `/` al final |
   | `PORT` | `8080` |
4. **Settings → Networking**: "Generate Domain" apuntando al puerto `8080`.
5. **Settings → Deploy**:
   - Pre-deploy Command: `python -m alembic upgrade head` (si la migración falla, el deploy se cancela y
     sigue corriendo la versión anterior).
   - Custom Start Command: **vacío** (se usa el `CMD` del Dockerfile). Ojo: no confundirlo con el pre-deploy.
   - Healthcheck Path: `/health`. Restart Policy: On Failure.
6. **Settings → Source**: branch `main` con auto deploy activado.

Nunca mostrar ni mandar en capturas el valor de `SECRET_KEY` ni la URL de la base (`railway variables`
los imprime). Inventario de todas las claves y cuándo se usa cada una: [CREDENCIALES.md](CREDENCIALES.md).

### CLI de Railway
Una vez por PC (PowerShell, en la carpeta del proyecto):
```powershell
npm i -g @railway/cli
railway login
railway link                       # elegir el proyecto, el entorno production y el servicio web
ssh-keygen -t ed25519              # si no existe ~/.ssh/id_ed25519
railway ssh keys add               # registra la llave pública para usar railway ssh
```
Uso diario:
```powershell
railway logs                       # logs del deploy activo
railway ssh python -m scripts.seed_demo --reset --password <clave>
railway ssh                        # shell dentro del contenedor (para los scripts que piden datos)
```

### Agregar un negocio en producción
1. El logo va por git: guardarlo como `assets/negocios/{slug}/logo.png`, commit, PR y merge (el deploy lo publica).
   No usar `--logo` dentro de Railway: el disco del contenedor se borra en cada deploy.
2. En `railway ssh` (shell interactiva, porque `crear_usuario_negocio` pide la contraseña por teclado):
   ```bash
   python -m scripts.crear_negocio --slug barberia-juan --nombre "Barbería Juan" \
       --sellos 10 --premio "Corte gratis" --color-fondo "#1F2937" \
       --servicio "Corte" --servicio "Corte + barba" --servicio "Barba"
   python -m scripts.crear_usuario_negocio --negocio barberia-juan \
       --email juan@correo.cl --nombre "Juan" --rol dueno
   ```
3. El QR del local apunta a `<BASE_URL>/n/barberia-juan`.
