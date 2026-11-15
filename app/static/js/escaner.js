// Escáner QR del cajero (html5-qrcode, servida desde /static/vendor).
// Lee el serial del pase y abre la ficha del cliente: /panel/cliente/{serial}.
(() => {
  const raiz = document.querySelector("[data-escaner]");
  if (!raiz) return;

  const abrir = raiz.querySelector("[data-escaner-abrir]");
  const visor = raiz.querySelector("[data-escaner-visor]");
  const estado = raiz.querySelector("[data-escaner-estado]");
  const cerrar = raiz.querySelector("[data-escaner-cerrar]");
  const error = raiz.querySelector("[data-escaner-error]");

  // El QR del pase contiene solo el serial (UUID). También se acepta la URL del pase
  // (/p/{serial}), por si se escanea el QR de "Mostrar QR del pase".
  const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
  const SOLO_SERIAL = new RegExp(`^${UUID}$`, "i");
  const URL_PASE = new RegExp(`/p/(${UUID})(?:[/?#]|$)`, "i");

  let lector = null;
  let leyendo = false;
  let avisoTimer = null;

  function serialDe(texto) {
    const limpio = texto.trim();
    if (SOLO_SERIAL.test(limpio)) return limpio.toLowerCase();
    const enUrl = limpio.match(URL_PASE);
    return enUrl ? enUrl[1].toLowerCase() : null;
  }

  function mostrarError(mensaje) {
    error.textContent = mensaje;
    error.hidden = false;
  }

  function mostrarEstado(mensaje, temporal = false) {
    clearTimeout(avisoTimer);
    estado.textContent = mensaje;
    if (temporal) {
      avisoTimer = setTimeout(() => {
        estado.textContent = "Apunta al QR de la tarjeta del cliente.";
      }, 2500);
    }
  }

  async function detener() {
    if (lector && leyendo) {
      leyendo = false;
      try {
        await lector.stop();
      } catch (_) {
        // Ya estaba detenido: no importa.
      }
    }
    visor.hidden = true;
    abrir.hidden = false;
  }

  let navegando = false;

  function alLeer(texto) {
    // La librería entrega el mismo QR varias veces por segundo: solo se usa la primera lectura.
    if (navegando) return;
    const serial = serialDe(texto);
    if (!serial) {
      mostrarEstado("Ese QR no es una tarjeta de este local.", true);
      return;
    }
    navegando = true;
    mostrarEstado("Abriendo tarjeta…");
    // Se libera la cámara antes de navegar (en algunos teléfonos queda tomada si no).
    detener().finally(() => {
      window.location.href = `/panel/cliente/${serial}`;
    });
  }

  async function iniciar() {
    error.hidden = true;
    if (!window.isSecureContext) {
      mostrarError(
        "La cámara solo funciona con HTTPS. Abre el panel desde la dirección https:// " +
          "(o busca al cliente por celular)."
      );
      return;
    }
    if (typeof Html5Qrcode === "undefined") {
      mostrarError("No se pudo cargar el escáner. Recarga la página o busca por celular.");
      return;
    }

    abrir.hidden = true;
    visor.hidden = false;
    mostrarEstado("Abriendo la cámara…");
    lector =
      lector ||
      new Html5Qrcode("lector", {
        formatsToSupport: [Html5QrcodeSupportedFormats.QR_CODE],
        verbose: false,
      });

    try {
      await lector.start(
        { facingMode: "environment" }, // cámara trasera
        {
          fps: 10,
          // Recuadro guía del 70% del lado menor del video.
          qrbox: (ancho, alto) => {
            const lado = Math.floor(Math.min(ancho, alto) * 0.7);
            return { width: lado, height: lado };
          },
        },
        alLeer,
        () => {} // cada cuadro sin QR llama aquí: se ignora
      );
      leyendo = true;
      mostrarEstado("Apunta al QR de la tarjeta del cliente.");
    } catch (e) {
      await detener();
      mostrarError(
        "No se pudo abrir la cámara. Revisa que el navegador tenga permiso de cámara " +
          "(o busca al cliente por celular)."
      );
    }
  }

  abrir.addEventListener("click", iniciar);
  cerrar.addEventListener("click", detener);
  // Al salir de la página (o pasarla a segundo plano en iOS) se apaga la cámara.
  window.addEventListener("pagehide", detener);

  // "Escanear otro" desde la ficha llega con #escanear: la cámara se abre sola.
  if (window.location.hash === "#escanear") {
    history.replaceState(null, "", window.location.pathname);
    iniciar();
  }
})();
