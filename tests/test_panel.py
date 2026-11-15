from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.models import Cliente, Negocio, Transaccion
from app.plantillas import hace, ocultar_email, ocultar_telefono

T0 = datetime(2026, 11, 2, 15, 0, tzinfo=UTC)


@pytest.fixture
def cliente(db, local) -> Cliente:
    c = Cliente(
        negocio_id=local.id,
        nombre="Camila Rojas",
        telefono="+56912345678",
        sellos_actuales=3,
        consentimiento_en=T0,
    )
    db.add(c)
    db.commit()
    return c


@pytest.fixture
def cliente_ajeno(db) -> Cliente:
    """Cliente de otro negocio: el cajero de `local` no debe poder verlo ni tocarlo."""
    otro = Negocio(
        slug="otra-barberia",
        nombre="Otra Barbería",
        sellos_para_premio=8,
        descripcion_premio="Barba gratis",
        color_fondo="#000000",
        color_texto="#FFFFFF",
        color_etiqueta="#FFFFFF",
    )
    db.add(otro)
    db.flush()
    c = Cliente(negocio_id=otro.id, nombre="Ajeno", email="ajeno@correo.cl", consentimiento_en=T0)
    db.add(c)
    db.commit()
    return c


@pytest.fixture
def accion(con_sesion, csrf):
    """accion(cliente, "sello" | "canje", forzar=...): envía el formulario del panel."""
    token = csrf(con_sesion, "/panel")

    def _accion(cliente: Cliente, que: str, seguir: bool = True, **datos):
        return con_sesion.post(
            f"/panel/cliente/{cliente.serial}/{que}",
            data={"csrf": token, **datos},
            follow_redirects=seguir,
        )

    return _accion


def transacciones(db, cliente: Cliente) -> list[Transaccion]:
    db.expire_all()  # la app escribe con su propia sesión
    return list(db.scalars(select(Transaccion).where(Transaccion.cliente_id == cliente.id)))


# --- ficha ---


def test_ficha_requiere_sesion(navegador, cliente):
    r = navegador.get(f"/panel/cliente/{cliente.serial}", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/panel/login"


def test_ficha_muestra_al_cliente(con_sesion, cliente):
    r = con_sesion.get(f"/panel/cliente/{cliente.serial}")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    html = r.text
    assert "Camila Rojas" in html
    assert "3/10" in html
    assert "+56 9 •••• 5678" in html
    assert "12345678" not in html  # el número completo nunca se muestra
    assert "Última visita: nunca" in html
    assert "+1 sello" in html
    assert "Canjear premio" not in html
    assert "data-qr-pase" in html


def test_ficha_de_otro_negocio_no_existe(db, con_sesion, cliente_ajeno, accion):
    assert con_sesion.get(f"/panel/cliente/{cliente_ajeno.serial}").status_code == 404
    for que in ("sello", "canje"):
        r = accion(cliente_ajeno, que)
        assert r.status_code == 404
        assert "Cliente no encontrado" in r.text
    assert transacciones(db, cliente_ajeno) == []


def test_serial_inexistente(con_sesion):
    r = con_sesion.get("/panel/cliente/no-existe")
    assert r.status_code == 404
    assert "Cliente no encontrado" in r.text


# --- sumar sello ---


def test_sumar_sello(db, con_sesion, cliente, cajero, accion):
    r = accion(cliente, "sello")
    assert r.status_code == 200
    assert r.url.path == f"/panel/cliente/{cliente.serial}"  # POST → redirect → GET
    assert "Sello sumado" in r.text
    assert "Ahora tiene 4/10 sellos." in r.text
    assert "Última visita: recién" in r.text

    [t] = transacciones(db, cliente)
    assert (t.tipo, t.cantidad, t.usuario_negocio_id) == ("sello", 1, cajero.id)

    # El aviso aparece una sola vez: recargar la ficha no lo repite ni suma otro sello.
    r = con_sesion.get(f"/panel/cliente/{cliente.serial}")
    assert "Sello sumado" not in r.text
    assert len(transacciones(db, cliente)) == 1


def test_con_cooldown_la_ficha_ofrece_forzar(con_sesion, cliente, accion):
    accion(cliente, "sello")
    html = con_sesion.get(f"/panel/cliente/{cliente.serial}").text
    assert "Ya recibió un sello hace poco" in html
    assert "Faltan 59 min" in html or "Faltan 60 min" in html
    assert "Forzar sello" in html
    assert "+1 sello" not in html


def test_segundo_sello_sin_forzar_se_rechaza(db, cliente, accion):
    # Ej. dos cajeros escanean a la vez, o la ficha estaba abierta desde antes del primer sello.
    accion(cliente, "sello")
    r = accion(cliente, "sello")
    assert "No se sumó el sello" in r.text
    assert "recibió un sello hace poco" in r.text
    assert len(transacciones(db, cliente)) == 1


def test_forzar_sello_queda_como_ajuste(db, cliente, accion):
    accion(cliente, "sello")
    r = accion(cliente, "sello", forzar="si")
    assert "Sello forzado" in r.text
    assert "Ahora tiene 5/10 sellos." in r.text
    assert [t.tipo for t in transacciones(db, cliente)] == ["sello", "ajuste"]


def test_forzar_sin_cooldown_es_sello_normal(db, cliente, accion):
    r = accion(cliente, "sello", forzar="si")
    assert "Sello sumado" in r.text
    assert [t.tipo for t in transacciones(db, cliente)] == ["sello"]


def test_sin_cooldown_configurado_se_puede_sumar_seguido(db, con_sesion, local, cliente, accion):
    local.minutos_entre_sellos = 0
    db.commit()
    accion(cliente, "sello")
    assert "+1 sello" in con_sesion.get(f"/panel/cliente/{cliente.serial}").text
    accion(cliente, "sello")
    assert len(transacciones(db, cliente)) == 2


# --- completar la tarjeta y canjear ---


def test_completar_tarjeta_y_canjear(db, con_sesion, cliente, accion):
    cliente.sellos_actuales = 9
    db.commit()

    r = accion(cliente, "sello")
    assert "¡Completó la tarjeta! Ya puede canjear su premio." in r.text
    assert "Canjear premio" in r.text
    assert "+1 sello" not in r.text
    assert "Forzar sello" not in r.text

    r = accion(cliente, "canje")
    assert "Premio canjeado" in r.text
    assert "Entrégale: Corte gratis" in r.text
    assert "0/10" in r.text
    assert "Premios canjeados: 1" in r.text

    db.refresh(cliente)
    assert (cliente.sellos_actuales, cliente.premios_canjeados) == (0, 1)
    assert [(t.tipo, t.cantidad) for t in transacciones(db, cliente)] == [
        ("sello", 1),
        ("canje", -10),
    ]


def test_tarjeta_llena_no_acepta_mas_sellos(db, cliente, accion):
    cliente.sellos_actuales = 10
    db.commit()
    r = accion(cliente, "sello", forzar="si")
    assert "No se sumó el sello" in r.text
    assert "ya está completa" in r.text
    assert transacciones(db, cliente) == []


def test_canje_sin_sellos_suficientes(db, cliente, accion):
    r = accion(cliente, "canje")
    assert "No se canjeó" in r.text
    assert "Faltan sellos para el premio (3/10)." in r.text
    assert transacciones(db, cliente) == []


# --- seguridad de los formularios ---


@pytest.mark.parametrize("que", ["sello", "canje"])
def test_acciones_sin_csrf_se_rechazan(db, con_sesion, cliente, que):
    cliente.sellos_actuales = 10  # para que el canje fuera posible
    db.commit()
    r = con_sesion.post(f"/panel/cliente/{cliente.serial}/{que}", follow_redirects=False)
    assert r.status_code == 403
    assert transacciones(db, cliente) == []


def test_acciones_sin_sesion_van_al_login(db, navegador, cliente):
    r = navegador.post(f"/panel/cliente/{cliente.serial}/sello", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/panel/login"
    assert transacciones(db, cliente) == []


def test_el_aviso_no_aparece_en_la_ficha_de_otro_cliente(db, con_sesion, local, cliente, accion):
    otro = Cliente(
        negocio_id=local.id, nombre="Otro", telefono="+56987654321", consentimiento_en=T0
    )
    db.add(otro)
    db.commit()
    # El cajero suma un sello y, antes de ver la confirmación, abre la ficha de otro cliente.
    assert accion(cliente, "sello", seguir=False).status_code == 303
    assert "Sello sumado" not in con_sesion.get(f"/panel/cliente/{otro.serial}").text


# --- helpers de plantillas ---


def test_ocultar_contacto():
    assert ocultar_telefono("+56912345678") == "+56 9 •••• 5678"
    assert ocultar_telefono(None) is None
    assert ocultar_email("camila@gmail.com") == "c•••@gmail.com"
    assert ocultar_email(None) is None


@pytest.mark.parametrize(
    ("hace_cuanto", "texto"),
    [
        (timedelta(seconds=20), "recién"),
        (timedelta(minutes=5), "hace 5 min"),
        (timedelta(hours=3), "hace 3 h"),
        (timedelta(days=1, hours=2), "ayer"),
        (timedelta(days=3), "hace 3 días"),
        (timedelta(days=20), "13 oct"),
    ],
)
def test_hace(hace_cuanto, texto):
    ahora = T0  # 2 nov 2026, 12:00 en Chile
    assert hace(ahora - hace_cuanto, ahora) == texto
    assert hace(None) == "nunca"


# --- inicio: escáner y búsqueda ---


def test_inicio_carga_el_escaner_local(con_sesion):
    html = con_sesion.get("/panel").text
    assert "Escanear tarjeta" in html
    # La librería se sirve desde nuestro servidor, no desde un CDN.
    src = "/static/vendor/html5-qrcode-2.3.8/html5-qrcode.min.js"
    assert src in html
    assert "cdn" not in html.lower()
    r = con_sesion.get(src)
    assert r.status_code == 200
    assert "Html5Qrcode" in r.text


@pytest.fixture
def buscar(con_sesion, csrf):
    token = csrf(con_sesion, "/panel")

    def _buscar(texto: str, seguir: bool = False):
        return con_sesion.post(
            "/panel/buscar", data={"csrf": token, "busqueda": texto}, follow_redirects=seguir
        )

    return _buscar


@pytest.mark.parametrize("texto", ["9 1234 5678", "+56 9 1234-5678", "912345678", " 56912345678 "])
def test_buscar_por_celular_en_cualquier_formato(cliente, buscar, texto):
    r = buscar(texto)
    assert r.status_code == 303
    # Va a la ficha por serial: el teléfono nunca queda en una URL.
    assert r.headers["location"] == f"/panel/cliente/{cliente.serial}"


def test_buscar_por_correo(db, local, buscar):
    c = Cliente(negocio_id=local.id, nombre="Ana", email="ana@correo.cl", consentimiento_en=T0)
    db.add(c)
    db.commit()
    r = buscar("  Ana@Correo.CL ")
    assert r.headers["location"] == f"/panel/cliente/{c.serial}"


@pytest.mark.parametrize(
    ("texto", "mensaje"),
    [
        ("9 8765 4321", "No hay ningún cliente con ese celular."),
        ("nadie@correo.cl", "No hay ningún cliente con ese correo."),
        # Coincidencia exacta: fragmentos o nombres no listan clientes.
        ("5678", "Escribe un celular"),
        ("Camila", "Escribe un celular"),
        ("", "Escribe un celular"),
    ],
)
def test_buscar_sin_resultado(cliente, buscar, texto, mensaje):
    r = buscar(texto)
    assert r.status_code == 200
    assert mensaje in r.text
    assert "Camila Rojas" not in r.text


def test_buscar_no_encuentra_clientes_de_otro_negocio(cliente_ajeno, buscar):
    r = buscar("ajeno@correo.cl")
    assert r.status_code == 200
    assert "No hay ningún cliente con ese correo." in r.text


def test_buscar_exige_sesion_y_csrf(con_sesion, cliente):
    anonimo = TestClient(app)
    r = anonimo.post("/panel/buscar", data={"busqueda": "912345678"}, follow_redirects=False)
    assert r.headers["location"] == "/panel/login"
    r = con_sesion.post("/panel/buscar", data={"busqueda": "912345678"}, follow_redirects=False)
    assert r.status_code == 403


def test_escanear_otro_abre_la_camara(con_sesion, cliente):
    assert 'href="/panel#escanear"' in con_sesion.get(f"/panel/cliente/{cliente.serial}").text
