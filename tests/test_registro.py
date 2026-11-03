from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select

from app.main import app
from app.models import Cliente, Negocio
from app.schemas import RegistroCliente, mensajes_de_error
from app.services.clientes import normalizar_email, normalizar_telefono

T0 = datetime(2026, 11, 2, 15, 0, tzinfo=UTC)
VALIDO = {"nombre": "Camila Rojas", "telefono": "9 1234 5678", "consentimiento": "si"}


@pytest.fixture
def navegador():
    """Un TestClient nuevo por test: cada uno con sus propias cookies, como un teléfono distinto."""
    return TestClient(app)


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


def contar_clientes(db) -> int:
    return db.scalar(select(func.count()).select_from(Cliente))


# --- normalización y validación ---


@pytest.mark.parametrize(
    "entrada",
    ["912345678", "9 1234 5678", "+56912345678", "+56 9 1234 5678", "56912345678", "(9) 1234-5678"],
)
def test_normalizar_telefono(entrada):
    assert normalizar_telefono(entrada) == "+56912345678"


@pytest.mark.parametrize("entrada", ["12345678", "812345678", "9123", "+1 912345678", "abc"])
def test_telefono_invalido(entrada):
    with pytest.raises(ValueError, match="9 dígitos"):
        normalizar_telefono(entrada)


def test_normalizar_email():
    assert normalizar_email("  Camila@Correo.CL ") == "camila@correo.cl"
    with pytest.raises(ValueError):
        normalizar_email("sin-arroba")


def errores(**datos) -> list[str]:
    with pytest.raises(ValidationError) as e:
        RegistroCliente(
            **({"nombre": "Ana", "telefono": "912345678", "consentimiento": True} | datos)
        )
    return mensajes_de_error(e.value)


def test_schema_valido_normaliza():
    datos = RegistroCliente(
        nombre="  Ana   María ",
        telefono="9 1234 5678",
        email="",
        cumple_dia="29",
        cumple_mes="2",
        cumple_anio="",
        consentimiento=True,
    )
    assert (datos.nombre, datos.telefono, datos.email) == ("Ana María", "+56912345678", None)
    assert (datos.cumple_dia, datos.cumple_mes, datos.cumple_anio) == (29, 2, None)


@pytest.mark.parametrize(
    ("datos", "mensaje"),
    [
        ({"telefono": "", "email": ""}, "al menos uno"),
        ({"consentimiento": False}, "política de privacidad"),
        ({"nombre": " "}, "Ingresa tu nombre"),
        ({"cumple_dia": 31, "cumple_mes": 2}, "no existe"),
        ({"cumple_dia": 29, "cumple_mes": 2, "cumple_anio": 2023}, "no existe"),
        ({"cumple_dia": 10}, "día y mes"),
        ({"cumple_anio": 1990}, "también día y mes"),
        ({"cumple_dia": 1, "cumple_mes": 1, "cumple_anio": 1800}, "año"),
        ({"cumple_dia": "abc", "cumple_mes": 1}, "fecha de cumpleaños"),
    ],
)
def test_schema_errores(datos, mensaje):
    assert any(mensaje in m for m in errores(**datos))


# --- landing ---


def test_landing_muestra_formulario_y_vista_previa(navegador, negocio):
    respuesta = navegador.get("/n/barberia-juan")

    assert respuesta.status_code == 200
    html = respuesta.text
    assert "Barbería Juan" in html and "Corte gratis" in html
    assert "0/10" in html
    assert 'name="telefono"' in html and 'href="/privacidad"' in html


def test_landing_inexistente_o_inactiva(navegador, db, negocio):
    assert navegador.get("/n/no-existe").status_code == 404
    negocio.activo = False
    db.commit()
    assert navegador.get("/n/barberia-juan").status_code == 404


# --- registro ---


def test_registro_crea_cliente_y_redirige_al_pase(navegador, db, negocio):
    respuesta = navegador.post("/n/barberia-juan", data=VALIDO, follow_redirects=False)

    cliente = db.scalar(select(Cliente))
    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == f"/p/{cliente.serial}"
    assert cliente.telefono == "+56912345678"
    assert cliente.consentimiento_en is not None
    cookie = respuesta.headers["set-cookie"]
    assert f"pase_barberia-juan={cliente.serial}" in cookie
    assert "Path=/n/barberia-juan" in cookie and "HttpOnly" in cookie


def test_registro_con_errores_conserva_lo_escrito(navegador, db, negocio):
    respuesta = navegador.post(
        "/n/barberia-juan", data={"nombre": "Camila Rojas", "telefono": "123"}
    )

    assert respuesta.status_code == 400
    assert "9 dígitos" in respuesta.text and "política de privacidad" in respuesta.text
    assert 'value="Camila Rojas"' in respuesta.text
    assert contar_clientes(db) == 0


def test_mismo_navegador_recupera_su_pase(navegador, db, negocio):
    navegador.post("/n/barberia-juan", data=VALIDO)
    serial = db.scalar(select(Cliente.serial))

    # Escribe el mismo número en otro formato desde el mismo teléfono.
    otra_vez = VALIDO | {"telefono": "+56 9 1234 5678"}
    respuesta = navegador.post("/n/barberia-juan", data=otra_vez, follow_redirects=False)

    assert respuesta.headers["location"] == f"/p/{serial}"
    assert contar_clientes(db) == 1


def test_otro_dispositivo_no_ve_el_pase_ajeno(navegador, db, negocio):
    TestClient(app).post("/n/barberia-juan", data=VALIDO)
    serial = db.scalar(select(Cliente.serial))

    respuesta = navegador.post("/n/barberia-juan", data=VALIDO | {"nombre": "Intruso"})

    assert respuesta.status_code == 200
    assert "Ya estás inscrito" in respuesta.text
    assert serial not in respuesta.text
    assert contar_clientes(db) == 1


def test_correo_existente_tambien_se_detecta(navegador, db, negocio):
    datos = {"nombre": "Ana", "email": "ana@correo.cl", "consentimiento": "si"}
    TestClient(app).post("/n/barberia-juan", data=datos)

    respuesta = navegador.post("/n/barberia-juan", data=datos | {"email": "ANA@correo.cl"})

    assert "Ya estás inscrito" in respuesta.text
    assert contar_clientes(db) == 1


def test_mismo_telefono_en_otro_negocio_es_otro_cliente(navegador, db, negocio):
    otro = Negocio(
        slug="cafe-luna",
        nombre="Café Luna",
        sellos_para_premio=8,
        descripcion_premio="Café",
        color_fondo="#000000",
        color_texto="#FFFFFF",
        color_etiqueta="#CCCCCC",
    )
    db.add(otro)
    db.commit()

    navegador.post("/n/barberia-juan", data=VALIDO)
    respuesta = navegador.post("/n/cafe-luna", data=VALIDO, follow_redirects=False)

    assert respuesta.status_code == 303
    assert contar_clientes(db) == 2


# --- volver a la landing ---


def test_landing_reconoce_al_cliente_registrado(navegador, db, negocio):
    navegador.post("/n/barberia-juan", data=VALIDO)
    serial = db.scalar(select(Cliente.serial))

    html = navegador.get("/n/barberia-juan").text
    assert "Ya tienes tu tarjeta" in html and f'href="/p/{serial}"' in html

    html_nuevo = navegador.get("/n/barberia-juan?nuevo=1").text
    assert "Ya tienes tu tarjeta" not in html_nuevo and 'name="telefono"' in html_nuevo


def test_abrir_el_pase_recuerda_el_telefono(navegador, db, negocio):
    TestClient(app).post("/n/barberia-juan", data=VALIDO)
    serial = db.scalar(select(Cliente.serial))

    navegador.get(f"/p/{serial}")  # ej. escaneó su pase en el local con un teléfono nuevo

    assert "Ya tienes tu tarjeta" in navegador.get("/n/barberia-juan").text


def test_cookie_de_otro_negocio_se_ignora(navegador, db, negocio):
    navegador.cookies.set("pase_barberia-juan", "serial-falso", path="/n/barberia-juan")
    assert "Ya tienes tu tarjeta" not in navegador.get("/n/barberia-juan").text


def test_privacidad(navegador):
    respuesta = navegador.get("/privacidad")
    assert respuesta.status_code == 200 and "Política de privacidad" in respuesta.text
