from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import Cliente, Negocio
from app.services import sellos

client = TestClient(app)
T0 = datetime(2026, 11, 2, 15, 0, tzinfo=UTC)


@pytest.fixture
def negocio(db) -> Negocio:
    n = Negocio(
        slug="barberia-juan",
        nombre="Barbería Juan",
        sellos_para_premio=10,
        descripcion_premio="Corte gratis",
        color_fondo="#1F2937",
        color_texto="#FFFFFF",
        color_etiqueta="#F59E0B",
    )
    db.add(n)
    db.commit()
    return n


@pytest.fixture
def cliente(db, negocio) -> Cliente:
    c = Cliente(
        negocio_id=negocio.id,
        nombre="Camila Rojas",
        telefono="+56912345678",
        sellos_actuales=3,
        consentimiento_en=T0,
    )
    db.add(c)
    db.commit()
    return c


# --- pase web ---


def test_pase_muestra_tarjeta_con_qr(cliente):
    respuesta = client.get(f"/p/{cliente.serial}")

    assert respuesta.status_code == 200
    html = respuesta.text
    assert "Barbería Juan" in html and "Camila Rojas" in html
    assert "3/10" in html
    assert 'class="segno"' in html  # el QR, como SVG inline
    assert cliente.serial[:8] in html
    assert "/static/js/pase.js" in html
    assert respuesta.headers["cache-control"] == "no-store"


def test_pase_no_expone_contacto(cliente):
    assert "+56912345678" not in client.get(f"/p/{cliente.serial}").text


def test_pase_inexistente(db):
    respuesta = client.get("/p/no-existe")
    assert respuesta.status_code == 404
    assert "No encontramos esta tarjeta" in respuesta.text


def test_pase_de_negocio_inactivo(db, negocio, cliente):
    negocio.activo = False
    db.commit()
    assert client.get(f"/p/{cliente.serial}").status_code == 404


def test_estado_del_pase(cliente):
    respuesta = client.get(f"/p/{cliente.serial}/estado")

    assert respuesta.status_code == 200
    estado = respuesta.json()
    assert {k: estado[k] for k in ("sellos", "total", "texto", "premio_disponible")} == {
        "sellos": 3,
        "total": 10,
        "texto": "3/10",
        "premio_disponible": False,
    }
    assert set(estado) == {"sellos", "total", "texto", "premio_disponible", "version"}


def test_estado_cambia_al_sumar_sello(db, cliente):
    antes = client.get(f"/p/{cliente.serial}/estado").json()

    sellos.sumar_sello(db, cliente.id, None, ahora=T0)

    despues = client.get(f"/p/{cliente.serial}/estado").json()
    assert despues["sellos"] == 4
    assert despues["version"] != antes["version"]


def test_estado_inexistente(db):
    assert client.get("/p/no-existe/estado").status_code == 404


def test_script_del_pase_se_sirve():
    assert client.get("/static/js/pase.js").status_code == 200
