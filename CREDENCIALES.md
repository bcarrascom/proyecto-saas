# Credenciales: cuál es cuál y cuándo se usa

**Este archivo nunca lleva valores**, solo dónde está cada cosa. Las claves se guardan en un gestor de
contraseñas (Bitwarden, 1Password, el de Google o el de Apple), no en git, ni en WhatsApp, ni en capturas.

Resumen rápido: las únicas claves que **se escriben a mano en el día a día** son las del panel
(sección 3). Todo lo demás se configura una vez y queda guardado.

---

## 1. Cuentas personales (las de Bruno)

| Cuenta | Para qué | Cuándo se usa | Si se pierde |
|---|---|---|---|
| **GitHub** (`bcarrascom`) | Repo del código. Railway despliega desde aquí. | Push, PR, merge. | Recuperación de GitHub. Activar 2FA. |
| **Railway** | Dashboard del servidor y la base de producción. | Dashboard (variables, deploys, logs) y `railway login` en la CLI (abre el navegador; la CLI guarda su sesión sola). | Recuperación de Railway (si se entró con GitHub, es la de GitHub). |
| **Google** *(Fase 4)* | Google Cloud (cuenta de servicio) y Google Pay & Wallet Console (cuenta emisora, cuentas de prueba). | Al configurar Google Wallet. | Recuperación de Google. |
| **Apple ID / Apple Developer** *(Fase 5b)* | Pass Type ID y certificados de Apple Wallet. | Al crear o renovar certificados (vencen cada año). | Recuperación de Apple. |
| **ngrok** *(opcional)* | Túnel alternativo de desarrollo. El authtoken queda en la config de ngrok. | Casi nunca: se usa cloudflared, que no tiene cuenta. | Panel de ngrok → nuevo authtoken. |

## 2. Llave SSH (en el PC de Bruno)

| Qué | Dónde | Cuándo se usa | Si se pierde |
|---|---|---|---|
| Llave `id_ed25519` (+ su frase de paso, si se le puso una) | `%USERPROFILE%\.ssh\` | `railway ssh` (correr scripts en producción, ej. `seed_demo`). | En otro PC o si se borra: `ssh-keygen -t ed25519` y `railway ssh keys add`. No hay que recuperarla, se crea otra. |

## 3. Usuarios del panel (las que se escriben a mano)

| Usuario | Dónde vale | Quién la define | Cuándo cambia | Si se olvida |
|---|---|---|---|---|
| `dueno@barberia-demo.cl`, `encargado@barberia-demo.cl` y `barbero@barberia-demo.cl` (**misma clave** para los tres; dueño, administrador y empleado) — **producción** | `https://proyecto-saas-production-31cc57a5.up.railway.app/panel` | `railway ssh python -m scripts.seed_demo --reset --password <clave>` | **Cada vez que se corre el reset** (antes de cada pitch o demo). El reset además cierra las sesiones abiertas: hay que volver a entrar. | Correr el reset con una clave nueva. |
| Los mismos correos demo — **local** | `http://localhost:8000/panel` (y por el túnel) | `uv run python -m scripts.seed_demo --reset --password <clave>` en el PC | Igual que arriba, pero es **otra base**: la clave local y la de producción son independientes. | Reset local con una clave nueva. |
| Usuarios de negocios reales (dueño, barberos) *(cuando haya locales)* | Panel de producción | La persona (o Bruno con ella) la escribe en `crear_usuario_negocio` (la pide por teclado, no queda en el historial). Mínimo 8 caracteres. | Hoy no se puede cambiar. | **Pendiente**: no hay forma de cambiar la clave de un usuario existente (llega en la Fase 3b, `feature/gestion-usuarios`). Nadie puede ver una clave: en la base solo queda un hash. |

Las claves demo no son secretas de verdad (la demo es pública), pero conviene no repetir ahí una clave personal.

## 4. Secretos del servidor (variables de entorno)

Nadie los escribe a mano en el día a día. Se configuran una vez en **Railway → servicio → Variables** (producción) o en `.env` (local). Nunca mostrarlos en capturas: `railway variables` los imprime.

| Variable | Qué es | Producción | Local | Si se filtra o se pierde |
|---|---|---|---|---|
| `SECRET_KEY` | Firma las cookies de sesión del panel. | Generada una vez (mínimo 32 caracteres). | Vacía: se usa una clave fija de desarrollo. | Generar otra (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) y cambiarla en Railway. Efecto: todos los usuarios del panel tienen que volver a entrar. |
| `DATABASE_URL` | Dirección y clave de la base de datos. | `${{Postgres.DATABASE_URL}}`: Railway pone la clave real, nadie la conoce ni la escribe. | `postgresql+psycopg://app:app@localhost:5432/fidelizacion` (`app`/`app`, de `docker-compose.yml`; no es secreta, solo existe en el PC). | Producción: se rota desde el servicio Postgres en Railway; la referencia se actualiza sola. |
| `GOOGLE_SA_JSON_B64` / `secrets/google-sa.json` *(Fase 4)* | Llave de la cuenta de servicio de Google (firma los links de Google Wallet). | Variable en base64. | Archivo en `secrets/` (ignorado por git). | Google Cloud → cuenta de servicio → borrar la llave y crear otra. |
| `APPLE_PASS_CERT_B64`, `APPLE_PASS_KEY_B64`, `APPLE_WWDR_CERT_B64`, `APPLE_PASS_KEY_PASSWORD` *(Fase 5b)* | Certificado y llave para firmar los pases de Apple y enviar avisos. La última es la clave de la llave, si tiene. | Variables en base64. | Archivos `.pem` en `secrets/`. | Revocar el certificado en Apple Developer y crear uno nuevo. Vence cada año: anotar la fecha. |

Para pasar un archivo a base64 sin que se vea en pantalla (PowerShell):
```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("secrets\google-sa.json")) | Set-Clipboard
```
y pegarlo directo en la variable de Railway.

## 5. Lo que parece clave pero no lo es

| Qué | Por qué no hay que guardarlo |
|---|---|
| `serial` del cliente (va en su QR y en `/p/{serial}`) | Lo genera la app. No contiene datos personales. |
| `auth_token` de Apple de cada cliente | Lo genera la app y lo usa el iPhone solo. |
| Token CSRF y cookie de sesión | Los maneja el navegador. |
| Cookie `pase_{slug}` | Recuerda el pase en el teléfono del cliente. |
