# PROGRESO

## Estado: Fase 3b en curso — parte 2/3 (servicios por sello) lista, falta la verificación manual.
Parte 1/3 (roles) verificada y mergeada (PR #12). Siguiente: `feature/gestion-usuarios`.
Se puede hacer pitch (checklist en `PITCH.md`).

## Hoja de ruta (acordada el 22-12-2026, tras mostrar el producto al socio)
Plan del negocio: terminar la v1 → 2 o 3 clientes → formalizar marca (nombre, identidad, dominio) → crecer.

1. **Fase 3b — Roles y servicios por sello** (sin costo):
   - `feature/roles`: tres roles con jerarquía, empleado < administrador < dueño.
   - `feature/servicios-por-sello`: el dueño define una lista de servicios y el cajero elige uno al sellar
     (historial y métricas por servicio).
   - `feature/gestion-usuarios`: el dueño administra a sus trabajadores desde el panel y cada uno puede
     cambiar su clave.
2. **Fase 4 — Google Wallet.**
3. **Lo indispensable de la Fase 6 para el primer cliente:** QR imprimible, rate limiting, revisión legal de
   `/privacidad` y backups.
4. **Fase 5a** (código de Apple, gratis) → **5b** (99 USD, cuando un cliente confirmado lo justifique).
5. **Contacto a cambio de premios:** recolectar correo, teléfono o cumpleaños a cambio de un sello o premio,
   usando el pase como canal gratuito.
6. **Con 2 o 3 clientes:** marca, dominio, landing informativa y colores automáticos desde el logo.
7. **Futuro:** alta automática de locales con pago, envío de WhatsApp/SMS, IA para diseñar tarjetas y precios
   en los servicios para estadísticas.

### Decisiones (y por qué)
- **Pagos:** el socio pone los gastos iniciales y después se pagan a medias. Todos los pagos (Railway Hobby,
  Apple, dominio) quedan para justo antes de entregar al primer cliente.
- **Servicios sin precios ni categorías:** con precios e inventario sería un sistema de caja (fuera del MVP).
  Los precios pueden volver más adelante, solo para estadísticas.
- **Tres roles con jerarquía** en vez de permisos sueltos por usuario: es simple de entender para un local y
  deja espacio para funciones futuras. El dueño asigna los roles.
- **Dominio después de la marca.** Mientras tanto, los QR apuntan a la URL de Railway. Al tener dominio propio
  se agrega al mismo servicio sin quitar el de Railway, así los QR y pases ya emitidos siguen funcionando.
- **Enviar WhatsApp o SMS queda para el futuro:** es pagado y es marketing, lo que exige un consentimiento
  distinto del de fidelización. Duda legal para Bruno: qué cambia con la Ley 21.719 (vigente desde diciembre
  de 2026) para el registro y para las promociones.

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

### Verificación manual ✅
- Bruno probó `crear_usuario_negocio` con ingreso de contraseña por teclado.

## Fase 2 — Producto visual, sin wallets ✅
Dividida en 3 branches: registro y pase web → panel del cajero → panel del dueño.

### Parte 1/3 — Registro y pase web ✅
- **Base visual**: `app/plantillas.py` (Jinja2 + helpers), `base.html`, `app/static/css/app.css`
  y la tarjeta como macro reutilizable (`publico/_tarjeta.html`). Colores del negocio como variables CSS.
- **Pase web** `GET /p/{serial}`: tarjeta con sellos y QR (SVG con `segno`, contiene solo el serial).
  `GET /p/{serial}/estado` (JSON sin datos personales) + `static/js/pase.js`: polling cada 4 s,
  animación del sello nuevo, pausa con la pestaña oculta.
- **Landing** `GET/POST /n/{slug}`: vista previa de la tarjeta y formulario; `app/services/clientes.py`
  (normalización de celular y correo, validación de cumpleaños, deduplicación) y `app/schemas.py`.
- **`/privacidad`**: borrador de política de privacidad.
- **Tests**: 96 en verde. Bruno verificó en su teléfono el pase en vivo y los casos del registro.

### Decisiones (y por qué)
- **Registro duplicado (decisión C)**: si el teléfono o correo ya existe, solo el navegador que tiene la
  cookie `pase_{slug}` con ese serial ve el pase; otro dispositivo ve "Ya estás inscrito, pide ayuda en el local".
  Evita que alguien que conozca un número ajeno vea y canjee esa tarjeta. Desvía la spec ("devolverle su pase
  existente") a propósito. Abrir `/p/{serial}` también guarda la cookie, para recuperar el pase en un teléfono nuevo
  (el panel del cajero deberá ofrecer mostrar el pase como QR para esto).
- **Cookie**: `HttpOnly`, `SameSite=Lax`, `Secure` en producción, `path=/n/{slug}`, 2 años; comparación con
  `secrets.compare_digest`.
- **Celular** se guarda como `+569XXXXXXXX` sin importar cómo se escriba, para que el UNIQUE detecte duplicados.
- **Polling en vez de WebSockets**: más simple, funciona detrás de cualquier proxy; 4 s es imperceptible en una demo.
- **QR generado en el servidor con `segno`** y no con JS por CDN: no depende del wifi del lugar del pitch y se testea.
- **Fuentes del sistema**, sin Google Fonts: la página no depende de servicios externos.
- **Diseño básico a propósito**: primero que todo el flujo funcione; el diseño elaborado es una etapa posterior.
- **`SesionBD = Annotated[Session, Depends(get_db)]`** en `app/db.py`: estilo actual de FastAPI (y evita B008).
- **Dependencias nuevas**: `jinja2`, `python-multipart` (FastAPI la exige para formularios), `segno`.

### Parte 2/3 — Panel del cajero ✅
- **Login** `/panel/login` (`app/auth.py`): sesión en cookie firmada (`SessionMiddleware`, `HttpOnly`,
  `SameSite=Lax`, `Secure` en producción). Solo guarda id de usuario, hora del login y token CSRF.
- **Vencimiento**: todos los lunes a las 04:00 hora de Chile (`proximo_corte`), con tope de 7 días en la cookie.
  En cada request se revisa que el usuario y su negocio sigan activos.
- **CSRF** en todos los POST del panel (campo oculto, `compare_digest`). `SesionYCsrf` valida la sesión antes
  que el CSRF: con la sesión vencida, el cajero va al login en vez de ver un 403.
- **Ficha** `/panel/cliente/{serial}`: nombre, contacto enmascarado, última visita, tarjeta, "+1 sello",
  "Forzar sello" (con cooldown, confirmación, queda como `ajuste`), "Canjear premio" (con tarjeta llena)
  y "Mostrar QR del pase" (URL `/p/{serial}` para recuperar el pase en otro teléfono, decisión C).
- **Escáner** (`static/js/escaner.js`): `html5-qrcode` 2.3.8 servida desde `static/vendor/`, cámara trasera,
  acepta el serial o la URL del pase; "Escanear otro" abre la cámara sola (`/panel#escanear`).
- **Búsqueda** `POST /panel/buscar`: celular o correo exacto, normalizado igual que en el registro.
- **Tests**: 161 en verde. Bruno verificó el flujo completo con ngrok (22 pruebas manuales, teléfono + PC).

### Decisiones de la parte 2 (y por qué)
- **`html5-qrcode` servida por nosotros y no por CDN** (desvía la sección 3 del CLAUDE.md, aprobado por Bruno):
  un punto de falla menos y versión fija. Descargada del registro de npm con el sha512 verificado; incluye su
  `LICENSE` (Apache-2.0). La librería no publica versiones desde 2023.
- **Corte de sesión los lunes 04:00** (pedido de Bruno: el cajero entra una vez por semana). A las 4 AM no hay
  nadie atendiendo. Quien entra un domingo tiene que volver a entrar el lunes: es esperado.
- **Búsqueda por POST y con coincidencia exacta**: con GET el teléfono quedaría en la URL, el historial y los
  logs (sección 5). La coincidencia exacta impide listar clientes por fragmentos. Como teléfono y correo son
  únicos por negocio, hay a lo más un resultado: se va directo a la ficha (no hay pantalla de resultados).
- **POST → redirect → GET con aviso en la sesión**: recargar la ficha no repite el sello; el aviso se muestra
  una vez y solo en la ficha del mismo cliente.
- **Cooldown visible antes de intentar** (`sellos.minutos_de_cooldown`): la regla real sigue en `sumar_sello`.
- **Login**: mensaje de error único (no revela si el correo existe) y verificación contra un hash falso cuando
  el correo no existe (mismo tiempo de respuesta).
- **`SECRET_KEY` obligatoria en producción** (mínimo 32 caracteres); en desarrollo se usa una clave fija.
- **Dependencia nueva**: `itsdangerous` (la exige `SessionMiddleware`; mencionada en la sección 9).

### Parte 3/3 — Panel del dueño ✅ (PR #5 + `feature/clientes-dueno`)
- **Servicio** `app/services/metricas.py`: inscritos, nuevos, visitas, forzadas, recurrentes (con %), canjes,
  cumpleaños del mes, visitas por día y lista de clientes con última visita. Períodos 7 días / 30 días / todo.
- **`/dueno`** (solo rol `dueno`; `staff` vuelve a `/panel` sin mensaje): selector de período, 4 cifras,
  gráfico de visitas y cumpleaños del mes con contacto completo.
- **Gráfico SVG** generado en el servidor (`app/graficos.py`): eje con números redondos, valor solo en el máximo y
  en hoy, tabla alternativa ("Ver como tabla"). `static/js/dueno.js` muestra el detalle de la barra tocada.
- **`/dueno/clientes`**: lista con contacto completo, sellos, visitas y última visita; cada fila abre la ficha
  del cliente (`/panel/cliente/{serial}`) para sumar o canjear. Búsqueda en el navegador.
- **Menú** Escanear / Métricas / Clientes, visible solo para el dueño.
- **Tests**: 236 en verde. Revisado con capturas en celular (390 px) y pantalla ancha (1280 px).

### Decisiones de la parte 3 (y por qué)
- **Gráfico en SVG del servidor y no Chart.js** (desvía la sección 3; decidido por Bruno, CLAUDE.md actualizado):
  sin dependencias, aparece al instante, nítido en proyector y testeable. Chart.js queda como mejora para un plan
  más completo/premium; si se agrega, servido por nosotros, no por CDN. El SVG mide 340 unidades de ancho:
  en el celular el texto queda a su tamaño real y en un proyector crece en proporción.
- **Períodos = días completos en hora de Chile** ("7 días" = hoy y los 6 anteriores desde medianoche), para que
  las cifras y las barras cubran exactamente lo mismo. Se agrupa en Postgres con `timezone('America/Santiago', …)`.
- **Recurrentes usa todo el historial**, no el período: "volvió al menos una vez" es una característica del cliente.
- **"Todo" agrupa por semana si pasa de 92 días**: 300 barras no se leen en un celular.
- **Una sola definición de visita** (`ES_VISITA`) para métricas, gráfico y lista.
- **Contacto completo solo para el dueño** (el cajero sigue viendo el enmascarado), decidido por Bruno.
- **Búsqueda de la lista en el navegador** (decidido por Bruno): lo que se escribe no viaja en la URL ni queda en
  logs (sección 5). Ignora tildes y mayúsculas; con 3+ dígitos busca en el celular. Se mandan todos los clientes:
  liviano para un local (cientos o pocos miles); si algún negocio crece mucho, paginar.
- **Período en la URL** (`?periodo=7d`): no es dato personal y permite recargar o guardar la vista.
- **`/` redirige a `/panel`** (303, no permanente: si después hay una landing del producto se cambia sin que los
  navegadores tengan guardada la redirección). **Favicon** = "sello lleno": `favicon.svg` es la fuente; el `.ico`
  (16/32/48) y el `apple-touch-icon.png` (180, para el panel en la pantalla de inicio del iPhone) se generaron
  desde la misma figura con un script de un solo uso (sin agregar Pillow).

### Pendientes y dudas para Bruno
- **Revisión legal de `/privacidad`** antes de operar con clientes reales (sección 14). Hoy indica "solicítalo
  en el local" para los derechos de eliminación; falta definir si se agrega un correo de contacto.
- El formulario público no tiene protección CSRF ni rate limiting (no hay sesión que robar; rate limiting es Fase 6).
- **Rate limiting del login** del panel: hoy no hay límite de intentos. Va en la Fase 6 junto con el del registro.
- **Antes de cada demo, `seed_demo --reset`**: los datos se generan relativos al día en que se corre (a las
  2 semanas "últimos 7 días" sale casi vacío) y el reset borra los registros de prueba con datos reales.
  Para pitch con producción: `PITCH.md`.

### Verificación manual de la fase ✅ (28-11-2026)
Bruno hizo las 13 pruebas con el PC como cliente y un iPhone como cajero/dueño, por un túnel de Cloudflare:
`/` → login y favicon, menú del dueño, métricas por período y detalle del gráfico, registro en `/n/barberia-demo`,
escaneo del QR del pase, "+1 sello", el sello aparece solo en el pase, la métrica y la lista de clientes suben,
búsqueda sin tildes y por dígitos, la fila abre la ficha, el `staff` no entra a `/dueno` y la vista en pantalla ancha.
Todas pasaron.

### Decisión: túnel de desarrollo con Cloudflare (`cloudflared`) en vez de ngrok
- La página de aviso de ngrok gratis (`ERR_NGROK_6024`, "You are about to visit…") se dibuja con un JavaScript
  de `cdn.ngrok.com`; en Safari del iPhone de Bruno quedaba en blanco y la petición nunca llegaba a la app.
  Quitar el aviso exige un plan pagado de ngrok.
- `cloudflared tunnel --url http://127.0.0.1:8000` es gratis, sin cuenta y sin página de aviso. Costo: la URL
  cambia cada vez que se levanta (actualizar `BASE_URL` y reiniciar uvicorn). Es una herramienta de desarrollo,
  no una dependencia del proyecto. ngrok sigue sirviendo en Android/PC.
- Para pitch no aplica: en la Fase 3 la URL pública es la de Railway.

### Notas
- En Windows, `uvicorn --reload` puede colgarse al recargar si hay páginas con polling abiertas:
  usar `--timeout-graceful-shutdown 2` (ver README).
- `zoneinfo` necesita la base de zonas horarias (`America/Santiago`). En Windows viene con el paquete `tzdata`
  (dependencia indirecta, solo `win32` en `uv.lock`); en la imagen de producción la trae Debian (ver Fase 3).
- En este Windows, `uv run <herramienta>` falla con "uv trampoline failed to canonicalize script path":
  usar `uv run python -m <herramienta>` (el README ya usa esa forma).
- ngrok: usar `ngrok http 127.0.0.1:8000` (con `8000` a secas intenta IPv6 y falla con `ERR_NGROK_8012`).
- `cloudflared`: si `winget install --id Cloudflare.cloudflared` se cancela (pide permisos de administrador), usar el
  `.exe` suelto del release oficial en `%USERPROFILE%\herramientas\` (ver README).

## Fase 3 — Deploy en Railway ✅
URL: `https://proyecto-saas-production-31cc57a5.up.railway.app`. Configuración paso a paso en el README
("Producción (Railway)"); checklist de pitch en `PITCH.md`.

### Hecho (PRs #8 y #9)
- **`Dockerfile`**: `python:3.12-slim` + `uv` (versión fija) con `uv sync --frozen --no-dev`, usuario sin
  privilegios (`app`), `PYTHONUNBUFFERED=1` para que los logs salgan al instante (una línea por petición).
- **`.dockerignore`**: deja fuera secretos (`.env`, `secrets/`, llaves y certificados), `.git`, tests y `CLAUDE.md`.
- **`DATABASE_URL`**: `app/config.py` convierte `postgresql://` y `postgres://` (lo que entrega Railway) a
  `postgresql+psycopg://`, con tests en `tests/test_config.py`.
- **Railway**: servicio web + Postgres; migraciones como pre-deploy (`python -m alembic upgrade head`),
  healthcheck en `/health`, auto deploy desde `main`. `seed_demo` cargado con `railway ssh`.
- **Tests**: 244 en verde. Antes del primer deploy se probó la imagen en local: migración desde una base vacía
  con URL `postgresql://`, `seed_demo` dentro del contenedor y el flujo completo (13 pasos) por HTTP.

### Decisiones (y por qué)
- **Sin el paquete `tzdata`** (decidido por Bruno: lo más seguro de funcionar): se verificó que `python:3.12-slim`
  trae la base de zonas horarias de Debian y que `America/Santiago` funciona dentro de la imagen. Si se cambia
  la imagen base, volver a revisarlo (comentario en el `Dockerfile`).
- **Configuración en el dashboard y no en `railway.toml`**: Railway no aplica Config as Code en servicios nuevos
  y deja de leer `railway.toml` el 2027-01-01; el reemplazo (`.railway/railway.ts`) exige npm/TypeScript.
  Se borró el archivo para que no aparente configurar algo; los pasos quedaron en el README.
- **`uvicorn --host ''`**: abre un socket IPv4 y otro IPv6. Railway hace el healthcheck por IPv6, y `--host ::`
  en asyncio escucha solo IPv6 (deja fuera IPv4).
- **`--proxy-headers --forwarded-allow-ips '*'`**: el proxy de Railway termina el HTTPS; así las redirecciones
  salen con `https://` y la cookie `Secure` funciona. Solo el proxy de Railway llega al contenedor.
- **Migración como pre-deploy**: si falla, el deploy se cancela y sigue la versión anterior (nunca queda la app
  nueva con la base vieja).
- **Logos por git** (decidido por Bruno): `assets/negocios/{slug}/logo.png` en el repo. El disco del contenedor
  se borra en cada deploy; un volumen o un bucket sería un servicio más que mantener (y pagar).
- **Demo en un negocio separado** (`barberia-demo`, decidido por Bruno): `seed_demo` solo toca ese slug, así
  que regenerarlo antes de un pitch no afecta a los negocios reales.

### Lecciones del deploy
- El primer deploy falló el healthcheck porque `python -m alembic upgrade head` quedó en "Custom Start Command"
  en vez de "Pre-deploy Command": el contenedor migraba y terminaba, uvicorn nunca arrancaba. El manifest del
  deploy (`railway deployment list --json` / GraphQL) muestra qué comandos usó realmente.
- "Auto deploy unavailable / Could not load branches" = falta instalar o dar acceso a la GitHub App de Railway.

### Verificación manual de la fase ✅ (10-12-2026)
Bruno repitió las 13 pruebas de la Fase 2 contra la URL de Railway con el teléfono en datos móviles (fuera de su
red): login, métricas, registro, escaneo, sello en vivo en el pase, métricas y lista de clientes, búsqueda,
restricción del `staff` y el QR de "Mostrar QR del pase" apuntando a la URL de producción. Todas pasaron.

### Pendientes para Bruno
- **Plan de Railway**: el trial dura 30 días o 5 USD; antes de que termine, pasar a Hobby (~5 USD/mes)
  o el servicio se detiene.
- **Dominio definitivo** antes de imprimir QR para locales reales (Fase 6) y antes de configurar Google (Fase 4)
  o emitir pases de Apple (5b): los QR impresos, los `origins` del JWT de Google y el `webServiceURL` de los
  pases de Apple quedan atados a `BASE_URL`. Cambiarlo = nueva variable `BASE_URL` + dominio en Networking.
- **Backup de la base** (Fase 6): documentar cómo respaldar y restaurar el Postgres de Railway.
- Base local `prueba_deploy` (de la prueba de la imagen): se puede borrar con
  `docker compose exec db psql -U app -d fidelizacion -c "DROP DATABASE prueba_deploy"`.

## Fase 3b — Roles y servicios por sello (en curso)

### Parte 1/3 — Roles con jerarquía (`feature/roles`) ✅ (PR #12, verificada el 26-12-2026)
- **`app/permisos.py`**: roles `empleado` < `administrador` < `dueno` y permisos con nombre, cada uno con su rol
  mínimo por defecto. `puede(usuario, permiso)` es la única pregunta que hace el resto del código.
- **Migración `0002`**: `staff` → `empleado` (la columna `rol` crece a 20 caracteres) y `negocios.permisos`
  (JSONB, NULL = valores por defecto). Reversible.
- **Panel**: métricas y clientes exigen `ver_metricas` (por defecto, desde administrador); "Forzar sello" y
  "Canjear" se revisan en el servidor; la ficha oculta los botones que el rol no puede usar y lo explica;
  contacto completo con `ver_contacto_completo`.
- **Scripts**: `crear_negocio --permiso permiso=rol` (repetible), `crear_usuario_negocio` con los 3 roles,
  `seed_demo` con un usuario por rol (nuevo: `encargado@barberia-demo.cl`, administrador).
- **Tests**: 291 en verde (47 nuevos: tabla de permisos completa, ajustes por negocio, migración en ambos
  sentidos con datos, lo que ve cada rol, formularios armados a mano).

### Decisiones (y por qué)
- **Permisos con nombre y no preguntas por rol** (pedido de Bruno: cada negocio puede tener reglas distintas).
  Un ajuste solo cambia desde qué rol vale un permiso: la jerarquía se mantiene y sigue siendo fácil de explicar
  a un local. Los ajustes los configura Bruno por CLI; una pantalla para el dueño queda para cuando un local lo pida.
- **`gestionar_usuarios` es fijo del dueño**: si se pudiera bajar, un administrador podría darse cualquier rol.
- **Un ajuste inválido en la BD se ignora** (vale el por defecto) además de validarse al guardar: una fila mala
  nunca abre permisos ni rompe el panel.
- **Revertir la migración baja al administrador a `staff`**: nadie gana permisos por volver a una versión anterior.
- **La ruta `/dueno` se mantiene** aunque ahora también entre el administrador: cambiarla rompería enlaces
  guardados y no le aporta nada al usuario.
- **Sin el permiso de contacto, la lista de clientes tampoco lo filtra**: el buscador solo usa el nombre y los
  4 dígitos visibles (si no, el teléfono completo quedaría escondido en el HTML).
- **El seed usa un solo número al azar para elegir quién registra cada visita**: la misma semilla sigue dando el
  mismo historial.

### Parte 2/3 — Servicios por sello (`feature/servicios-por-sello`)
- **Migración `0003`**: tabla `servicios` (lista plana por negocio: nombre, orden, activo; nombre único por
  negocio) y `transacciones.servicio_id` (NULL en canjes, en "Otro servicio" y en el historial anterior).
  Reversible: al bajar se pierde qué servicio tuvo cada visita, pero las visitas quedan.
- **`app/services/servicios.py`**: agregar, renombrar, ordenar, desactivar y reactivar. `sellos.sumar_sello`
  recibe `servicio_id` y lo valida bajo el mismo lock (activo y del mismo negocio).
- **Ficha del cajero**: un botón por servicio (un toque) + "Otro servicio"; al forzar, un selector obligatorio.
  Sin lista de servicios queda igual que antes. Un toque bloquea todos los botones de la ficha (`panel.js`).
- **Historial en la ficha** (permiso `ver_historial`): últimos 20 movimientos con fecha, tipo, servicio y quién.
- **`/dueno/servicios`** (permiso `editar_servicios`) y menú según permisos: cada sección aparece solo si el rol
  puede entrar en ese negocio.
- **Métricas**: bloque "Visitas por servicio" del período, con barras y porcentaje; "Sin servicio" al final.
- **Scripts**: `crear_negocio --servicio NOMBRE` (repetible, no duplica); `seed_demo` con 4 servicios.
- **Tests**: 348 en verde (57 nuevos).

### Decisiones (y por qué)
- **Los servicios no se borran, se desactivan**: el historial y las métricas siguen mostrando su nombre.
  Agregar uno con el nombre de uno desactivado lo reactiva (mismo id: su historial no se parte en dos).
- **Nombres sin distinguir mayúsculas** ("Corte" = "corte"), hasta 40 caracteres (caben en un botón) y como
  máximo 20 activos (más botones ya no se eligen de un toque).
- **"Otro servicio" existe** para que el cajero nunca quede bloqueado si falta algo en la lista; esas visitas
  aparecen como "Sin servicio" en las métricas (si son muchas, la lista está incompleta).
- **El sello forzado también pide servicio** (fue una visita real), con un selector `required`: es un caso poco
  frecuente y no vale la pena una pantalla de botones.
- **Un valor de servicio mal formado se rechaza** en vez de sumarse "sin servicio": un formulario roto no deja
  visitas sin clasificar.
- **El historial muestra quién registró cada movimiento**: sirve de control (quién forzó un sello) y el
  administrador ve los nombres de sus compañeros (aceptado al aprobar el plan).
- **Un formulario por botón de servicio** (no `name`/`value` en el botón): `panel.js` deshabilita los botones al
  enviar y un botón deshabilitado no manda su valor.
- **Métricas agrupadas por id, no por nombre**: un servicio renombrado sigue siendo uno solo.
- **El seed elige los servicios con un generador al azar aparte**: con la misma semilla y fecha, el historial
  es idéntico al de antes (verificado comparando contra la versión de `main`).

### Notas para el deploy
- Al mergear, Railway corre la migración `0003` sola. Después hay que correr
  `railway ssh python -m scripts.seed_demo --reset --password <clave>` para que la demo tenga servicios (y el
  encargado de la parte 1). El `--reset` de la versión anterior del seed **no** sirve: no sabe borrar servicios.
- Observación: el número de sellos forzados del seed depende del día en que se corre (con la fecha de hoy
  salen 0). Si para el pitch conviene que siempre haya alguno, es un ajuste chico del seed.
