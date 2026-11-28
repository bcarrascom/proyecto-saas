// Panel del dueño. Dos ayudas independientes; cada una se activa solo si su página la tiene.

// 1) Gráfico de métricas: al tocar, pasar el mouse o enfocar con el teclado una barra,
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

// 2) Lista de clientes: filtro en el navegador. Lo que se escribe nunca sale del teléfono
// (no va en la URL ni al servidor). Ignora tildes y mayúsculas, igual que para_buscar() en
// app/plantillas.py; si se escriben 3 o más dígitos, también busca en el celular.
(() => {
  const campo = document.querySelector("[data-buscador-campo]");
  const lista = document.querySelector("[data-lista]");
  if (!campo || !lista) return;

  const filas = [...lista.children];
  const cuenta = document.querySelector("[data-lista-cuenta]");
  const vacia = document.querySelector("[data-lista-vacia]");
  const textoCuenta = cuenta.textContent.trim();

  const normalizar = (texto) =>
    texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/\s+/g, " ").trim();

  const filtrar = () => {
    const consulta = normalizar(campo.value);
    const digitos = campo.value.replace(/\D/g, "");
    let visibles = 0;
    for (const fila of filas) {
      const coincide =
        !consulta ||
        fila.dataset.buscar.includes(consulta) ||
        (digitos.length >= 3 && fila.dataset.digitos.includes(digitos));
      fila.hidden = !coincide;
      if (coincide) visibles += 1;
    }
    cuenta.textContent = consulta ? `${visibles} de ${filas.length}` : textoCuenta;
    vacia.hidden = visibles > 0;
  };

  document.querySelector("[data-buscador]").hidden = false;
  campo.addEventListener("input", filtrar);
  filtrar(); // si el navegador restauró el texto al volver atrás, la lista ya sale filtrada
})();
