from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic.config import Config
from sqlalchemy import select, text

from alembic import command
from app.models import Cliente, Negocio, Transaccion
from app.permisos import POR_DEFECTO, ROLES, puede, rol_minimo, validar_ajustes
from scripts.crear_negocio import crear_negocio, parsear_permisos
from scripts.crear_usuario_negocio import crear_usuario_negocio

RAIZ = Path(__file__).resolve().parents[1]


def usuario(rol, permisos=None):
    return SimpleNamespace(rol=rol, negocio=SimpleNamespace(permisos=permisos))


# --- reglas ---

# La tabla acordada con Bruno: qué puede cada rol si el negocio no ajustó nada.
POR_ROL = {
    "empleado": {"sumar_sello", "forzar_sello", "canjear"},
    "administrador": {
        "sumar_sello",
        "forzar_sello",
        "canjear",
        "ver_contacto_completo",
        "ver_metricas",
        "ver_historial",
        "editar_servicios",
    },
    "dueno": set(POR_DEFECTO),
}


@pytest.mark.parametrize("rol", ROLES)
@pytest.mark.parametrize("permiso", sorted(POR_DEFECTO))
def test_permisos_por_defecto(rol, permiso):
    assert puede(usuario(rol), permiso) == (permiso in POR_ROL[rol])


def test_un_ajuste_sube_el_rol_minimo():
    ajustes = {"forzar_sello": "administrador"}
    assert not puede(usuario("empleado", ajustes), "forzar_sello")
    assert puede(usuario("administrador", ajustes), "forzar_sello")
    assert puede(usuario("empleado", ajustes), "sumar_sello")  # los demás no cambian


def test_un_ajuste_baja_el_rol_minimo():
    assert puede(usuario("empleado", {"ver_metricas": "empleado"}), "ver_metricas")


def test_los_permisos_fijos_ignoran_el_ajuste():
    ajustes = {"gestionar_usuarios": "empleado"}
    assert rol_minimo(SimpleNamespace(permisos=ajustes), "gestionar_usuarios") == "dueno"
    assert not puede(usuario("administrador", ajustes), "gestionar_usuarios")


def test_un_ajuste_invalido_en_la_bd_vale_el_por_defecto():
    assert puede(usuario("empleado", {"forzar_sello": "jefe"}), "forzar_sello")


def test_rol_desconocido_no_puede_nada():
    assert not puede(usuario("staff"), "sumar_sello")


def test_permiso_desconocido_es_un_error_de_programacion():
    with pytest.raises(KeyError):
        puede(usuario("dueno"), "borrar_todo")


def test_validar_ajustes_quita_los_que_ya_son_por_defecto():
    ajustes = {"canjear": "administrador", "forzar_sello": "empleado"}
    assert validar_ajustes(ajustes) == {"canjear": "administrador"}


@pytest.mark.parametrize(
    ("ajustes", "mensaje"),
    [
        ({"borrar_todo": "dueno"}, "Permiso desconocido"),
        ({"gestionar_usuarios": "administrador"}, "no se puede cambiar"),
        ({"canjear": "jefe"}, "Rol inválido"),
    ],
)
def test_validar_ajustes_rechaza(ajustes, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        validar_ajustes(ajustes)


# --- script crear_negocio ---

DATOS = {
    "nombre": "Barbería Juan",
    "sellos_para_premio": 10,
    "descripcion_premio": "Corte gratis",
    "color_fondo": "#1F2937",
}


def test_negocio_nuevo_sin_ajustes(db):
    assert crear_negocio(db, "barberia-juan", **DATOS).permisos is None


def test_ajustes_se_suman_y_el_por_defecto_los_quita(db):
    crear_negocio(db, "barberia-juan", permisos={"canjear": "administrador"}, **DATOS)
    n = crear_negocio(
        db, "barberia-juan", actualizar=True, permisos={"forzar_sello": "administrador"}
    )
    assert n.permisos == {"canjear": "administrador", "forzar_sello": "administrador"}

    n = crear_negocio(db, "barberia-juan", actualizar=True, permisos={"canjear": "empleado"})
    assert n.permisos == {"forzar_sello": "administrador"}

    n = crear_negocio(db, "barberia-juan", actualizar=True, permisos={"forzar_sello": "empleado"})
    assert n.permisos is None


def test_ajuste_invalido_no_crea_el_negocio(db):
    with pytest.raises(ValueError, match="no se puede cambiar"):
        crear_negocio(db, "barberia-juan", permisos={"gestionar_usuarios": "empleado"}, **DATOS)
    assert db.scalar(select(Negocio)) is None


def test_parsear_permisos():
    assert parsear_permisos([" canjear = administrador "]) == {"canjear": "administrador"}
    for malo in ("canjear", "canjear=", "=dueno"):
        with pytest.raises(ValueError, match="Formato"):
            parsear_permisos([malo])


def test_crear_usuario_con_los_roles_nuevos(db):
    crear_negocio(db, "barberia-juan", **DATOS)
    u = crear_usuario_negocio(db, "barberia-juan", "m@b.cl", "Marcela", "administrador", "x" * 8)
    assert u.rol == "administrador"
    with pytest.raises(ValueError, match="Rol inválido"):
        crear_usuario_negocio(db, "barberia-juan", "k@b.cl", "Kevin", "staff", "x" * 8)


# --- migración 0002 ---


def test_migracion_convierte_los_roles_y_se_puede_revertir(db):
    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ / "alembic"))
    db.close()
    try:
        command.downgrade(config, "0001")
        with db.bind.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO negocios (slug, nombre, sellos_para_premio, descripcion_premio,"
                    " color_fondo, color_texto, color_etiqueta)"
                    " VALUES ('x', 'X', 10, 'p', '#000000', '#FFFFFF', '#FFFFFF')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO usuarios_negocio (negocio_id, email, hash_password, nombre, rol)"
                    " SELECT id, 'k@x.cl', 'h', 'Kevin', 'staff' FROM negocios"
                )
            )
        command.upgrade(config, "head")
        with db.bind.begin() as conn:
            assert conn.scalar(text("SELECT rol FROM usuarios_negocio")) == "empleado"
            conn.execute(text("UPDATE usuarios_negocio SET rol = 'administrador'"))

        # Al bajar de versión nadie gana permisos: el administrador vuelve a 'staff'.
        command.downgrade(config, "0001")
        with db.bind.begin() as conn:
            assert conn.scalar(text("SELECT rol FROM usuarios_negocio")) == "staff"
    finally:
        command.upgrade(config, "head")


# --- panel: lo que ve cada rol ---


@pytest.fixture
def camila(db, local) -> Cliente:
    c = Cliente(
        negocio_id=local.id,
        nombre="Camila Rojas",
        telefono="+56912345678",
        sellos_actuales=3,
        consentimiento_en=datetime(2026, 11, 2, 15, 0, tzinfo=UTC),
    )
    db.add(c)
    db.commit()
    return c


def transacciones(db, cliente: Cliente) -> list[Transaccion]:
    db.expire_all()  # la app escribe con su propia sesión
    return list(db.scalars(select(Transaccion).where(Transaccion.cliente_id == cliente.id)))


def test_el_administrador_entra_a_metricas_y_clientes(con_sesion_encargado):
    html = con_sesion_encargado.get("/panel").text
    assert 'href="/dueno"' in html
    for url in ("/dueno", "/dueno/clientes"):
        assert con_sesion_encargado.get(url, follow_redirects=False).status_code == 200


def test_contacto_en_la_ficha_segun_el_rol(navegador, entrar, cajero, encargado, camila):
    entrar(navegador, cajero.email)
    assert "+56 9 •••• 5678" in navegador.get(f"/panel/cliente/{camila.serial}").text

    entrar(navegador, encargado.email)
    html = navegador.get(f"/panel/cliente/{camila.serial}").text
    assert "+56 9 1234 5678" in html and "••••" not in html


def ajustar(db, local, **permisos):
    local.permisos = permisos
    db.commit()


def test_negocio_que_no_deja_forzar_al_empleado(db, local, con_sesion, csrf, camila):
    ajustar(db, local, forzar_sello="administrador")
    token = csrf(con_sesion, "/panel")
    url = f"/panel/cliente/{camila.serial}/sello"
    con_sesion.post(url, data={"csrf": token})  # primer sello: deja el cooldown

    html = con_sesion.get(f"/panel/cliente/{camila.serial}").text
    assert "Forzar sello" not in html and "Tu rol no puede forzar" in html

    # Un formulario armado a mano tampoco pasa.
    html = con_sesion.post(url, data={"csrf": token, "forzar": "si"}).text
    assert "Tu rol no tiene permiso" in html
    assert [t.tipo for t in transacciones(db, camila)] == ["sello"]


def test_negocio_que_no_deja_canjear_al_empleado(db, local, con_sesion, csrf, camila):
    ajustar(db, local, canjear="administrador")
    camila.sellos_actuales = local.sellos_para_premio
    db.commit()

    html = con_sesion.get(f"/panel/cliente/{camila.serial}").text
    assert "Canjear premio" not in html and "Tu rol no puede canjear" in html

    token = csrf(con_sesion, "/panel")
    html = con_sesion.post(f"/panel/cliente/{camila.serial}/canje", data={"csrf": token}).text
    assert "Tu rol no tiene permiso" in html
    assert transacciones(db, camila) == []


def test_negocio_con_metricas_solo_para_el_dueno(db, local, con_sesion_encargado):
    ajustar(db, local, ver_metricas="dueno")
    assert 'href="/dueno"' not in con_sesion_encargado.get("/panel").text
    r = con_sesion_encargado.get("/dueno", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/panel")


def test_metricas_sin_contacto_completo_no_lo_filtra_en_la_lista(
    db,
    local,
    con_sesion_encargado,
    camila,
):
    camila.email = "camila@correo.cl"
    db.commit()
    ajustar(db, local, ver_contacto_completo="dueno")

    html = con_sesion_encargado.get("/dueno/clientes").text
    assert "+56 9 •••• 5678" in html
    # Ni el teléfono completo ni el correo quedan escondidos en los atributos del buscador.
    assert "56912345678" not in html and "camila@correo.cl" not in html
    assert 'data-digitos="5678"' in html
