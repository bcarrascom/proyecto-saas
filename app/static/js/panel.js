// Comportamiento común de los formularios del panel:
// - data-confirmar="..." pide confirmación antes de enviar (forzar sello, canjear).
// - Bloquea el doble envío: un segundo toque no manda otro sello.
//   (El servidor igual lo rechazaría por el cooldown; esto evita el mensaje de error.)
(() => {
  document.addEventListener("submit", (evento) => {
    const form = evento.target;
    if (form.dataset.enviado) {
      evento.preventDefault();
      return;
    }
    if (form.dataset.confirmar && !window.confirm(form.dataset.confirmar)) {
      evento.preventDefault();
      return;
    }
    form.dataset.enviado = "1";
    // Los datos van en campos ocultos, no en el botón: deshabilitarlo no los pierde.
    form.querySelectorAll("button").forEach((b) => (b.disabled = true));
  });

  // Al volver con "atrás", el navegador puede restaurar la página con los botones deshabilitados.
  window.addEventListener("pageshow", (evento) => {
    if (!evento.persisted) return;
    document.querySelectorAll("form[data-enviado]").forEach((form) => {
      delete form.dataset.enviado;
      form.querySelectorAll("button").forEach((b) => (b.disabled = false));
    });
  });
})();
