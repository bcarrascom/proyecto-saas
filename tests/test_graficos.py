from datetime import date, timedelta

import pytest

from app.graficos import ANCHO_MAX_BARRA, MAX_ETIQUETAS_X, grafico_barras, paso_redondo
from app.services.metricas import Barra, Serie

LUNES_9 = date(2026, 11, 9)


def serie(*visitas, agrupacion="dia", desde=LUNES_9) -> Serie:
    paso = 7 if agrupacion == "semana" else 1
    return Serie(
        agrupacion,
        [Barra(desde + timedelta(days=i * paso), v) for i, v in enumerate(visitas)],
    )


def test_sin_datos_no_hay_grafico():
    assert grafico_barras(serie()) is None
    assert grafico_barras(serie(0, 0, 0)) is None


@pytest.mark.parametrize(
    ("maximo", "paso"),
    [(1, 1), (4, 1), (5, 2), (8, 2), (9, 5), (13, 5), (20, 5), (21, 10), (45, 20), (100, 50)],
)
def test_paso_redondo(maximo, paso):
    assert paso_redondo(maximo) == paso


def test_geometria_de_las_barras():
    g = grafico_barras(serie(0, 5, 10, 2, 0, 0, 1))
    # Máximo 10, paso 5 → líneas en 0, 5 y 10; la barra más alta llega justo al tope.
    assert [linea.valor for linea in g.lineas] == [0, 5, 10]
    assert g.lineas[0].y == g.base
    alta = g.barras[2]
    assert (alta.y, alta.alto) == (g.arriba, g.alto_area)
    for b in g.barras:
        assert b.y + b.alto == pytest.approx(g.base)  # todas parten de la misma base
        assert b.ancho == ANCHO_MAX_BARRA  # con 7 barras no se estiran más de 24
    # Las zonas táctiles cubren todo el ancho, sin huecos.
    assert g.barras[0].zona_x == g.izquierda
    assert g.barras[-1].zona_x + g.barras[-1].zona_ancho == pytest.approx(g.derecha)


def test_muchas_barras_se_angostan_y_dejan_separacion():
    g = grafico_barras(serie(*([1] * 90)))
    b = g.barras[0]
    assert b.ancho < ANCHO_MAX_BARRA
    assert b.zona_ancho - b.ancho == pytest.approx(2)


def test_trazo_redondeado_arriba_y_recto_en_la_base():
    g = grafico_barras(serie(4, 2))
    trazo = g.barras[0].trazo
    assert trazo.startswith("M")
    assert f",{g.base}V" in trazo  # parte en la base
    assert trazo.endswith(f"V{g.base}Z")  # y vuelve recto a la base
    assert trazo.count("Q") == 2  # solo las dos esquinas de arriba son curvas


def test_numeros_solo_en_el_maximo_y_en_el_ultimo():
    g = grafico_barras(serie(1, 9, 3, 2, 0, 1, 4))
    assert [b.mostrar_valor for b in g.barras] == [False, True, False, False, False, False, True]
    # Si el último es el máximo, un solo número.
    g = grafico_barras(serie(1, 2, 9))
    assert [b.mostrar_valor for b in g.barras] == [False, False, True]
    # Hoy sin visitas: no se escribe un "0" sobre la base.
    g = grafico_barras(serie(5, 2, 0))
    assert [b.mostrar_valor for b in g.barras] == [True, False, False]


def test_con_barras_angostas_no_se_pisan_los_numeros():
    g = grafico_barras(serie(*([1] * 88), 9, 3))  # el máximo pegado al último
    assert [i for i, b in enumerate(g.barras) if b.mostrar_valor] == [88]


def test_etiquetas_del_eje():
    g = grafico_barras(serie(1, 1, 1, 1, 1, 1, 1))
    assert [b.etiqueta_x for b in g.barras] == [
        "lun 9", "mar 10", "mié 11", "jue 12", "vie 13", "sáb 14", "dom 15",
    ]  # fmt: skip
    g = grafico_barras(serie(*([1] * 30), desde=date(2026, 10, 17)))
    etiquetas = [b.etiqueta_x for b in g.barras if b.etiqueta_x]
    assert len(etiquetas) <= MAX_ETIQUETAS_X
    assert g.barras[-1].etiqueta_x == "15 nov"  # hoy siempre lleva etiqueta


def test_detalle_de_cada_barra():
    g = grafico_barras(serie(1, 8))
    assert [b.detalle for b in g.barras] == ["Lunes 9 nov: 1 visita", "Martes 10 nov: 8 visitas"]
    g = grafico_barras(serie(3, agrupacion="semana"))
    assert g.barras[0].detalle == "Semana del 9 nov: 3 visitas"
