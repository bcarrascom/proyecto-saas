import re

import pytest
from fastapi.testclient import TestClient

from app import plantillas
from app.main import app
from app.models import Negocio

client = TestClient(app)


def negocio(sellos_para_premio=10, nombre="Barbería Demo") -> Negocio:
    # Objeto en memoria: renderizar la tarjeta no necesita BD.
    return Negocio(
        slug="barberia-demo",
        nombre=nombre,
        sellos_para_premio=sellos_para_premio,
        descripcion_premio="Corte gratis",
        color_fondo="#1F2937",
        color_texto="#FFFFFF",
        color_etiqueta="#F59E0B",
    )


def renderizar(n: Negocio, sellos: int, **kwargs) -> str:
    plantilla = plantillas.templates.env.from_string(
        '{% from "publico/_tarjeta.html" import tarjeta %}{{ tarjeta(n, s, **kw) }}'
    )
    return plantilla.render(n=n, s=sellos, kw=kwargs)


def test_tarjeta_dibuja_sellos_llenos_y_vacios():
    html = renderizar(negocio(), 6)

    assert len(re.findall(r'class="sello sello--lleno"', html)) == 6
    assert len(re.findall(r'class="sello"', html)) == 4
    assert "6/10" in html
    assert "--fondo: #1F2937" in html


def test_tarjeta_avisa_premio_solo_si_esta_completa():
    assert re.search(r"data-aviso-premio\s+hidden", renderizar(negocio(), 9))
    assert not re.search(r"data-aviso-premio\s+hidden", renderizar(negocio(), 10))


def test_tarjeta_sin_logo_muestra_iniciales(monkeypatch, tmp_path):
    monkeypatch.setattr(plantillas, "DIR_ASSETS_NEGOCIOS", tmp_path)
    html = renderizar(negocio(), 0)
    assert "tarjeta__iniciales" in html and ">BD<" in html


def test_tarjeta_con_logo(monkeypatch, tmp_path):
    (tmp_path / "barberia-demo").mkdir()
    (tmp_path / "barberia-demo" / "logo.png").write_bytes(b"png")
    monkeypatch.setattr(plantillas, "DIR_ASSETS_NEGOCIOS", tmp_path)

    html = renderizar(negocio(), 0)

    assert 'src="/assets/negocios/barberia-demo/logo.png"' in html


def test_tarjeta_escapa_datos_del_negocio():
    html = renderizar(negocio(nombre="<script>x</script>"), 0)
    assert "<script>x" not in html


@pytest.mark.parametrize(("total", "columnas"), [(5, 5), (6, 6), (8, 4), (10, 5), (12, 6), (20, 6)])
def test_columnas_de_la_grilla(total, columnas):
    assert plantillas.columnas_sellos(total) == columnas


def test_css_se_sirve():
    respuesta = client.get("/static/css/app.css")
    assert respuesta.status_code == 200
    assert ".tarjeta" in respuesta.text


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Constanza Álvarez", "constanza alvarez"),
        ("Ñandú PÉREZ", "nandu perez"),
        ("josé@correo.cl", "jose@correo.cl"),
    ],
)
def test_para_buscar_ignora_tildes_y_mayusculas(texto, esperado):
    assert plantillas.para_buscar(texto) == esperado


@pytest.mark.parametrize(
    ("telefono", "esperado"),
    [("+56912345678", "+56 9 1234 5678"), ("+541112345678", "+541112345678"), (None, None)],
)
def test_formatear_telefono(telefono, esperado):
    assert plantillas.formatear_telefono(telefono) == esperado


@pytest.mark.parametrize(("numero", "esperado"), [(0, "0"), (999, "999"), (1284, "1.284")])
def test_miles(numero, esperado):
    assert plantillas.miles(numero) == esperado
