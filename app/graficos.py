"""Gráfico de barras en SVG, calculado en el servidor (sin librerías de JS).

Aquí se calculan las coordenadas dentro de un viewBox fijo; la plantilla solo dibuja y el
navegador escala el SVG al ancho disponible (nítido en un celular y en un proyector).
"""

from dataclasses import dataclass
from datetime import date
from math import ceil

from app.plantillas import MESES_CORTOS
from app.services.metricas import Serie

# Medidas pensadas para un celular (~340 px de ancho útil): ahí el texto queda a su tamaño real
# y en pantallas más grandes todo crece en proporción. A la derecha queda espacio para que la
# etiqueta de hoy, centrada bajo la última barra, no se salga del dibujo.
ANCHO, ALTO = 340, 200
MARGEN_IZQ, MARGEN_DER, MARGEN_SUP, MARGEN_INF = 26, 18, 20, 24
ANCHO_MAX_BARRA = 24  # con pocas barras no se estiran: el resto del espacio queda de aire
SEPARACION = 2  # entre barras vecinas cuando son muchas
RADIO = 4  # esquinas redondeadas solo arriba; la base queda recta
MAX_DIVISIONES = 4  # líneas horizontales de referencia
MAX_ETIQUETAS_X = 7  # con 7 barras van todas; con más, una cada tanto
DISTANCIA_MIN_VALORES = 28  # dos números sobre barras más cerca que esto se pisarían

DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
DIAS_LARGOS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


@dataclass(frozen=True)
class BarraSvg:
    x: float  # centro
    y: float  # tope de la barra
    ancho: float
    alto: float
    zona_x: float  # zona táctil: todo el espacio de la barra, no solo lo pintado
    zona_ancho: float
    valor: int
    fecha: str  # "Jueves 12 nov" o "Semana del 9 nov"
    etiqueta_x: str | None  # texto bajo el eje, solo en algunas barras
    mostrar_valor: bool  # número sobre la barra: solo el máximo y el último período

    @property
    def detalle(self) -> str:
        """'Jueves 12 nov: 8 visitas' (lo que se lee al tocar la barra)."""
        return f"{self.fecha}: {'1 visita' if self.valor == 1 else f'{self.valor} visitas'}"

    @property
    def trazo(self) -> str:
        """Path SVG: rectángulo con las esquinas de arriba redondeadas."""
        r = min(RADIO, self.ancho / 2, self.alto)
        x0, x1 = self.x - self.ancho / 2, self.x + self.ancho / 2
        y, base = self.y, self.y + self.alto
        return (
            f"M{_n(x0)},{_n(base)}V{_n(y + r)}Q{_n(x0)},{_n(y)} {_n(x0 + r)},{_n(y)}"
            f"H{_n(x1 - r)}Q{_n(x1)},{_n(y)} {_n(x1)},{_n(y + r)}V{_n(base)}Z"
        )


@dataclass(frozen=True)
class LineaGuia:
    y: float
    valor: int


@dataclass(frozen=True)
class GraficoBarras:
    barras: list[BarraSvg]
    lineas: list[LineaGuia]  # incluye la base (valor 0)
    ancho: int = ANCHO
    alto: int = ALTO
    izquierda: int = MARGEN_IZQ
    derecha: int = ANCHO - MARGEN_DER
    arriba: int = MARGEN_SUP
    base: int = ALTO - MARGEN_INF

    @property
    def alto_area(self) -> int:
        return self.base - self.arriba


def grafico_barras(serie: Serie) -> GraficoBarras | None:
    """Geometría del gráfico de visitas. None si no hay nada que dibujar (todo en 0)."""
    n = len(serie.barras)
    if n == 0 or serie.maximo == 0:
        return None

    paso = paso_redondo(serie.maximo)
    tope = ceil(serie.maximo / paso) * paso
    alto_area = ALTO - MARGEN_SUP - MARGEN_INF
    base = ALTO - MARGEN_INF
    hueco = (ANCHO - MARGEN_IZQ - MARGEN_DER) / n
    ancho = max(1.0, min(ANCHO_MAX_BARRA, hueco - SEPARACION))

    con_valor = _con_valor(serie, hueco)
    cada = ceil(n / MAX_ETIQUETAS_X)
    # Las etiquetas se cuentan desde el final: la de hoy (o esta semana) siempre aparece.
    con_etiqueta = set(range(n - 1, -1, -cada))
    por_semana = serie.agrupacion == "semana"

    barras = []
    for i, b in enumerate(serie.barras):
        x = MARGEN_IZQ + hueco * (i + 0.5)
        alto = b.visitas / tope * alto_area
        barras.append(
            BarraSvg(
                x=round(x, 2),
                y=round(base - alto, 2),
                ancho=round(ancho, 2),
                alto=round(alto, 2),
                zona_x=round(x - hueco / 2, 2),
                zona_ancho=round(hueco, 2),
                valor=b.visitas,
                fecha=_fecha_larga(b.inicio, por_semana),
                etiqueta_x=_fecha_corta(b.inicio, n) if i in con_etiqueta else None,
                mostrar_valor=i in con_valor,
            )
        )

    lineas = [
        LineaGuia(y=round(base - v / tope * alto_area, 2), valor=v)
        for v in range(0, tope + 1, paso)
    ]
    return GraficoBarras(barras=barras, lineas=lineas)


def paso_redondo(maximo: int) -> int:
    """Paso del eje en números redondos (1, 2, 5, 10, 20, 50...), con hasta 4 divisiones."""
    escala = 1
    while True:
        for multiplo in (1, 2, 5):
            paso = multiplo * escala
            if ceil(maximo / paso) <= MAX_DIVISIONES:
                return paso
        escala *= 10


def _con_valor(serie: Serie, hueco: float) -> set[int]:
    """Barras que llevan su número encima: la más alta y la última (hoy), si no se pisan."""
    valores = [b.visitas for b in serie.barras]
    maximo = valores.index(max(valores))
    ultima = len(valores) - 1
    indices = {maximo}
    if valores[ultima] > 0 and (ultima - maximo) * hueco >= DISTANCIA_MIN_VALORES:
        indices.add(ultima)
    return indices


def _fecha_corta(d: date, n_barras: int) -> str:
    if n_barras <= 7:
        return f"{DIAS[d.weekday()]} {d.day}"
    return f"{d.day} {MESES_CORTOS[d.month - 1]}"


def _fecha_larga(d: date, por_semana: bool) -> str:
    if por_semana:
        return f"Semana del {d.day} {MESES_CORTOS[d.month - 1]}"
    return f"{DIAS_LARGOS[d.weekday()].capitalize()} {d.day} {MESES_CORTOS[d.month - 1]}"


def _n(v: float) -> str:
    """Número corto para el SVG: 12.0 → '12', 3.14159 → '3.14'."""
    return f"{v:.2f}".rstrip("0").rstrip(".")
