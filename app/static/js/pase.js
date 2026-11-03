// Actualiza el pase web en vivo: consulta el estado cada pocos segundos y,
// si cambió, redibuja los sellos con animación (sin recargar la página).
(() => {
  const raiz = document.querySelector("[data-pase]");
  if (!raiz) return;

  const INTERVALO_MS = 4000;
  const url = raiz.dataset.pase;
  let version = raiz.dataset.version;

  async function revisar() {
    if (document.hidden) return; // no gastar batería con la pestaña en segundo plano
    try {
      const respuesta = await fetch(url, { cache: "no-store" });
      if (!respuesta.ok) return;
      const estado = await respuesta.json();
      if (estado.version !== version) {
        version = estado.version;
        aplicar(estado);
      }
    } catch {
      // Sin conexión: se reintenta en el próximo ciclo.
    }
  }

  function aplicar(estado) {
    const lista = raiz.querySelector("[data-sellos]");
    const sellos = lista.querySelectorAll(".sello");
    // Si el negocio cambió la cantidad de sellos del premio, se redibuja todo.
    if (sellos.length !== estado.total) {
      location.reload();
      return;
    }

    let hayNuevo = false;
    sellos.forEach((sello, i) => {
      const lleno = i < estado.sellos;
      const estabaLleno = sello.classList.contains("sello--lleno");
      sello.classList.toggle("sello--lleno", lleno);
      sello.classList.remove("sello--nuevo");
      if (lleno && !estabaLleno) {
        void sello.offsetWidth; // reinicia la animación
        sello.classList.add("sello--nuevo");
        hayNuevo = true;
      }
    });

    raiz.querySelector("[data-texto-sellos]").textContent = estado.texto;
    lista.setAttribute("aria-label", `${estado.sellos} de ${estado.total} sellos`);
    raiz.querySelector("[data-aviso-premio]").hidden = !estado.premio_disponible;
    if (hayNuevo && navigator.vibrate) navigator.vibrate(80);
  }

  setInterval(revisar, INTERVALO_MS);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) revisar();
  });
})();
