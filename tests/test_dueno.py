from datetime import UTC, datetime, timedelta

import pytest

from app.config import ZONA_CHILE
from app.models import Cliente, Negocio, Transaccion


@pytest.fixture
def inscribir(db, local):
    """inscribir(nombre, telefono, negocio=local, cumple=(dia, mes)): inscrito hace 3 días."""

    def _inscribir(nombre, telefono, negocio=None, cumple=None) -> Cliente:
        hace_3_dias = datetime.now(UTC) - timedelta(days=3)
        dia, mes = cumple or (None, None)
        cliente = Cliente(
            negocio_id=(negocio or local).id,
            nombre=nombre,
            telefono=telefono,
            cumple_dia=dia,
            cumple_mes=mes,
            consentimiento_en=hace_3_dias,
            creado_en=hace_3_dias,
        )
        db.add(cliente)
        db.commit()
        return cliente

    return _inscribir


def hoy_en_chile():
    return datetime.now(ZONA_CHILE).date()


# --- acceso ---


def test_sin_sesion_va_al_login(navegador):
    r = navegador.get("/dueno", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/panel/login")


def test_el_cajero_vuelve_al_escaner(con_sesion):
    r = con_sesion.get("/dueno", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/panel")


def test_el_cajero_no_ve_el_menu(con_sesion):
    assert 'href="/dueno"' not in con_sesion.get("/panel").text


def test_el_dueno_ve_el_menu_en_el_escaner(con_sesion_dueno):
    html = con_sesion_dueno.get("/panel").text
    assert 'href="/dueno"' in html
    assert '<a href="/panel" aria-current="page">' in html


def test_el_dueno_tambien_puede_escanear(con_sesion_dueno):
    assert con_sesion_dueno.get("/panel", follow_redirects=False).status_code == 200


# --- métricas ---


def test_tablero_con_datos(db, con_sesion_dueno, inscribir):
    c = inscribir("Camila", "+56911112222")
    ayer = datetime.now(UTC) - timedelta(days=1)
    for tipo, cantidad in [("sello", 1), ("ajuste", 1), ("canje", -10)]:
        db.add(Transaccion(cliente_id=c.id, tipo=tipo, cantidad=cantidad, creado_en=ayer))
    db.commit()

    r = con_sesion_dueno.get("/dueno")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    html = r.text
    assert "de las cuales 1 forzada" in html
    assert "1 nuevo en los últimos 30 días" in html
    assert "1 de 1 con 2 o más visitas" in html
    assert "100%" in html
    assert "data-grafico" in html
    assert "2 visitas en los últimos 30 días" in html  # lectura inicial del gráfico
    assert '<a href="/dueno" aria-current="page">' in html


def test_sin_visitas_no_dibuja_el_grafico(con_sesion_dueno):
    html = con_sesion_dueno.get("/dueno").text
    assert "Todavía no hay visitas en los últimos 30 días." in html
    assert "data-grafico" not in html
    assert "Nadie de tus clientes cumple años este mes." in html


@pytest.mark.parametrize(
    ("consulta", "activo"),
    [("", "30d"), ("?periodo=7d", "7d"), ("?periodo=todo", "todo"), ("?periodo=inventado", "30d")],
)
def test_selector_de_periodo(con_sesion_dueno, consulta, activo):
    r = con_sesion_dueno.get(f"/dueno{consulta}")
    assert r.status_code == 200
    assert f'href="/dueno?periodo={activo}" aria-current="true"' in r.text
    assert r.text.count('aria-current="true"') == 1


def test_cumpleanos_con_contacto_completo(con_sesion_dueno, inscribir):
    hoy = hoy_en_chile()
    inscribir("Camila", "+56912345678", cumple=(hoy.day, hoy.month))
    html = con_sesion_dueno.get("/dueno").text
    assert "Camila" in html
    assert "+56 9 1234 5678" in html  # el dueño ve el número completo
    assert '<span class="insignia">Hoy</span>' in html


def test_no_muestra_clientes_de_otro_negocio(db, con_sesion_dueno, inscribir):
    otro = Negocio(
        slug="otro",
        nombre="Otro",
        sellos_para_premio=5,
        descripcion_premio="x",
        color_fondo="#000000",
        color_texto="#FFFFFF",
        color_etiqueta="#FFFFFF",
    )
    db.add(otro)
    db.commit()
    hoy = hoy_en_chile()
    inscribir("Ajeno", "+56999998888", negocio=otro, cumple=(hoy.day, hoy.month))
    html = con_sesion_dueno.get("/dueno").text
    assert "Ajeno" not in html
    assert "8888" not in html


def test_los_nombres_se_escapan(con_sesion_dueno, inscribir):
    hoy = hoy_en_chile()
    inscribir("<script>alert(1)</script>", "+56911112222", cumple=(hoy.day, hoy.month))
    html = con_sesion_dueno.get("/dueno").text
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
