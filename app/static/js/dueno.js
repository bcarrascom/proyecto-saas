// Gráfico del panel del dueño: al tocar, pasar el mouse o enfocar con el teclado una barra,
// la línea de lectura sobre el gráfico muestra su día y sus visitas. Sin JS el gráfico se ve
// igual (y la tabla tiene todos los valores): esto es solo una ayuda.
(() => {
  const grafico = document.querySelector("[data-grafico]");
  const lectura = document.querySelector("[data-grafico-lectura]");
  if (!grafico || !lectura) return;

  const textoInicial = lectura.textContent.trim();
  let activa = null;

  const mostrar = (barra) => {
    if (activa) activa.classList.remove("es-activa");
    activa = barra;
    if (barra) barra.classList.add("es-activa");
    // textContent (no innerHTML): el texto se muestra tal cual, nunca se interpreta como HTML.
    lectura.textContent = barra ? barra.dataset.detalle : textoInicial;
  };

  for (const barra of grafico.querySelectorAll("[data-barra]")) {
    barra.addEventListener("pointerenter", () => mostrar(barra));
    barra.addEventListener("click", () => mostrar(barra));
    barra.addEventListener("focus", () => mostrar(barra));
  }

  // Con el mouse, al salir del gráfico vuelve el total. Con el dedo la lectura se queda
  // mostrando la última barra tocada (si no, desaparecería apenas se levanta el dedo).
  grafico.addEventListener("pointerleave", (e) => {
    if (e.pointerType === "mouse") mostrar(null);
  });
  grafico.addEventListener("focusout", (e) => {
    if (!grafico.contains(e.relatedTarget)) mostrar(null);
  });
})();
