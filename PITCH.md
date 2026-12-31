# Checklist antes de un pitch

URL de producción: `https://proyecto-saas-production-31cc57a5.up.railway.app` (si cambia el dominio,
actualizar este archivo y regenerar el QR de la diapositiva).

Usuarios demo, uno por rol y los tres con la clave que se pase a `seed_demo --password`:
`dueno@barberia-demo.cl` (dueño), `encargado@barberia-demo.cl` (administrador: ve métricas y clientes)
y `barbero@barberia-demo.cl` (empleado: solo escanea, sella y canjea).

Los comandos `railway ...` se corren en PowerShell, desde la carpeta del proyecto (ahí quedó el `railway link`).

---

## Unos días antes
- [ ] **Railway activo.** En el dashboard → Usage / Billing: que el trial no haya vencido (30 días o 5 USD,
      lo que pase primero) o que ya esté el plan Hobby. Sin plan, Railway detiene el servicio.
- [ ] **Último deploy en verde.** Deployments → el último "Active"; `<URL>/health` responde `{"estado":"ok"}`.
- [ ] **CLI con sesión.** `railway whoami`; si falla, `railway login`. `railway status` debe mostrar el proyecto;
      si no, `railway link`.
- [ ] **QR para la diapositiva** (lleva al registro, para que el público o un voluntario se inscriba):
      ```powershell
      uv run python -c "import segno; segno.make('<URL>/n/barberia-demo', error='m').save(r'$env:USERPROFILE\Desktop\qr-barberia-demo.png', scale=12, border=2)"
      ```
      Probarlo escaneándolo con la cámara normal del teléfono.
- [ ] **Permiso de cámara en el teléfono del cajero.** En Safari, con el panel abierto: botón "aA" →
      Configuración del sitio web → Cámara → Permitir. Así no pregunta en medio de la demo.
- [ ] **Video de respaldo.** Grabar la pantalla del flujo completo una vez (registro → escaneo → sello que aparece
      → métricas). Si todo falla en el lugar, se muestra el video.
- [ ] **Ensayo cronometrado** del guion de abajo, con los mismos dos dispositivos que se usarán.

## El día del pitch (en la mañana, no el día anterior)
- [ ] **Regenerar los datos demo:**
      ```powershell
      railway ssh python -m scripts.seed_demo --reset --password <clave>
      ```
      El historial se crea relativo al momento en que se corre: hecho el mismo día, "7 días" y la barra de "hoy"
      tienen datos. `--reset` además borra los registros de prueba anteriores. Solo toca `barberia-demo`.
- [ ] **Revisar** `<URL>/health` y `<URL>/n/barberia-demo` desde el teléfono con datos móviles.
- [ ] **Iniciar sesión** como dueño en el teléfono y en el PC del proyector. La sesión del panel se corta los
      lunes a las 04:00: si el pitch es un lunes, entrar después de esa hora.
- [ ] **Teléfonos y PC:** batería cargada, brillo al máximo en la pantalla que muestra el pase (el QR se lee mejor),
      modo "No molestar" activado y datos móviles con saldo (para usar como hotspot si falla el wifi).

## Al llegar al lugar
- [ ] Probar internet en el PC y el teléfono abriendo `<URL>/health`. Si el wifi falla, hotspot del teléfono.
- [ ] Probar el proyector con `<URL>/dueno`: que el gráfico se lea desde el fondo (Ctrl + / Ctrl − para el zoom).
- [ ] Dejar abiertas las pestañas:
  - **PC/proyector:** la diapositiva con el QR (o `<URL>/n/barberia-demo`) y `<URL>/dueno?periodo=7d`.
  - **Teléfono del cajero:** `<URL>/panel` con la sesión iniciada.

## Guion sugerido (~2 minutos)
1. **Registro:** escanear el QR de la diapositiva (o abrir `/n/barberia-demo` en el PC) y registrarse.
   Aparece la tarjeta con 0/10, sin instalar nada.
2. **Sello:** con el teléfono del cajero, "Escanear" → apuntar al QR del pase → tocar el servicio
   (ej. "Corte"): elegir el servicio y sumar el sello es un solo toque.
   En unos 4 segundos el sello aparece solo en la tarjeta proyectada.
3. **Métricas:** cambiar a `/dueno`: visitas e inscritos subieron en 1, gráfico por día, visitas por
   servicio, recurrentes, cumpleaños del mes y la lista de clientes. Abrir un cliente desde la lista
   muestra su historial: qué servicio se hizo, cuándo y quién lo registró.
4. **Roles (opcional, si preguntan por los trabajadores):** entrar como `barbero@` muestra que el empleado
   no ve métricas, historial ni el contacto completo; cada local puede ajustar qué ve cada rol. El dueño
   arma su propia lista de servicios en "Servicios".
5. **Lo que viene:** la misma tarjeta en Google Wallet y Apple Wallet, con actualización automática.
   Decirlo como próximo paso, no como algo que ya funciona.

Si un voluntario se registra, usa sus datos reales: que acepte el consentimiento sabiendo que se borran
después del pitch (ver "Después").

## Si algo falla
| Problema | Qué hacer |
|---|---|
| Sin internet | Hotspot del teléfono. |
| El escáner no abre la cámara | Permiso de cámara (ver arriba). Mientras tanto: buscar por teléfono o correo en el panel. |
| El escáner no lee el QR | Subir el brillo de la pantalla del pase y alejar un poco el teléfono. O buscar por teléfono. |
| "Recibió un sello hace poco" al sumar | Es el anti doble-sello (60 min). Usar "Forzar sello" (pide elegir el servicio): de paso muestra el control antifraude ("sellos forzados" en métricas y en el historial). |
| Railway caído o deploy roto | Railway → Deployments → en el deploy anterior que funcionaba, "Redeploy". Si Railway entero está caído: video de respaldo (o levantar local + cloudflared, ver README, si hay tiempo). |
| Datos raros en métricas | Correr de nuevo `seed_demo --reset` (tarda segundos) y recargar. |

## Después del pitch
- [ ] **Borrar los registros del público:**
      ```powershell
      railway ssh python -m scripts.seed_demo --reset --password <clave>
      ```
      Elimina los datos personales de quienes se inscribieron (sección 14 del CLAUDE.md: los datos solo se usan
      para el programa de fidelización).
- [ ] Anotar en `PROGRESO.md` lo que preguntó el jurado o lo que falló, si fue algo relevante.

## Cuando existan las wallets (se agregará al terminar las Fases 4 y 5b)
- Google Wallet en modo demo: solo las cuentas de prueba pueden guardar el pase. Usar el teléfono propio
  (cuenta de prueba) y ofrecer el pase web a los demás.
- Apple Wallet: revisar que los certificados no estén vencidos.
