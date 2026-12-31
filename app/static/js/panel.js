// Comportamiento común de los formularios del panel:
// - data-confirmar="..." pide confirmación antes de enviar (forzar sello, canjear).
// - Bloquea el doble envío: un segundo toque no manda otro sello.
//   (El servidor igual lo rechazaría por el cooldown; esto evita el mensaje de error.)
// - Dentro de un contenedor data-un-envio (la ficha, con un botón por servicio), el bloqueo
//   abarca todos sus formularios: tocar "Corte" y luego "Barba" no manda dos sellos.
(() => {
  document.addEventListener("submit", (evento) => {
    const form = evento.target;
    const grupo = form.closest("[data-un-envio]") || form;
    if (grupo.dataset.enviado) {
      evento.preventDefault();
      return;
    }
    if (form.dataset.confirmar && !window.confirm(form.dataset.confirmar)) {
      evento.preventDefault();
      return;
    }
    grupo.dataset.enviado = "1";
    // Los datos van en campos ocultos, no en el botón: deshabilitarlo no los pierde.
    grupo.querySelectorAll("button").forEach((b) => (b.disabled = true));
  });

  // Al volver con "atrás", el navegador puede restaurar la página con los botones deshabilitados.
  window.addEventListener("pageshow", (evento) => {
    if (!evento.persisted) return;
    document.querySelectorAll("[data-enviado]").forEach((grupo) => {
      delete grupo.dataset.enviado;
      grupo.querySelectorAll("button").forEach((b) => (b.disabled = false));
    });
  });
})();
