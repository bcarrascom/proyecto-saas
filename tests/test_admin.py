import pytest

from app.auth import hashear, verificar
from app.models import UsuarioNegocio
from scripts import crear_negocio as script_negocio
from scripts.crear_negocio import crear_negocio
from scripts.crear_usuario_negocio import crear_usuario_negocio

DATOS = {
    "nombre": "Barbería Juan",
    "sellos_para_premio": 10,
    "descripcion_premio": "Corte gratis",
    "color_fondo": "#1F2937",
}


# --- hash de contraseñas ---


def test_hash_verifica_y_no_guarda_texto_plano():
    h = hashear("clave-segura")
    assert h != "clave-segura" and h.startswith("$argon2")
    assert verificar(h, "clave-segura")
    assert not verificar(h, "otra-clave")
    assert not verificar("no-es-un-hash", "clave-segura")


# --- crear_negocio ---


def test_crear_negocio_con_valores_por_defecto(db):
    negocio = crear_negocio(db, "barberia-juan", **DATOS)

    assert negocio.id is not None
    assert (negocio.color_texto, negocio.minutos_entre_sellos) == ("#FFFFFF", 60)


def test_crear_negocio_duplicado_falla_sin_actualizar(db):
    crear_negocio(db, "barberia-juan", **DATOS)

    with pytest.raises(ValueError, match="--actualizar"):
        crear_negocio(db, "barberia-juan", **DATOS)


def test_actualizar_solo_cambia_campos_dados(db):
    crear_negocio(db, "barberia-juan", **DATOS)

    negocio = crear_negocio(db, "barberia-juan", actualizar=True, color_fondo="#000000")

    assert (negocio.color_fondo, negocio.nombre) == ("#000000", "Barbería Juan")


def test_actualizar_negocio_inexistente(db):
    with pytest.raises(ValueError, match="No existe"):
        crear_negocio(db, "no-existe", actualizar=True, nombre="X")


@pytest.mark.parametrize(
    ("slug", "cambio", "mensaje"),
    [
        ("Barberia Juan", {}, "slug"),
        ("barberia-", {}, "slug"),
        ("barberia", {"color_fondo": "rojo"}, "#RRGGBB"),
        ("barberia", {"sellos_para_premio": 0}, "al menos 1"),
        ("barberia", {"minutos_entre_sellos": -1}, "negativos"),
    ],
)
def test_crear_negocio_valida_datos(db, slug, cambio, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        crear_negocio(db, slug, **(DATOS | cambio))


def test_crear_negocio_exige_datos_obligatorios(db):
    with pytest.raises(ValueError, match="descripcion_premio"):
        crear_negocio(db, "barberia", nombre="X", sellos_para_premio=5, color_fondo="#000000")


def test_copiar_logo(tmp_path, monkeypatch):
    monkeypatch.setattr(script_negocio, "RAIZ", tmp_path)
    origen = tmp_path / "logo-original.png"
    origen.write_bytes(b"\x89PNG fake")

    destino = script_negocio.copiar_logo("barberia-juan", origen)

    assert destino == tmp_path / "assets" / "negocios" / "barberia-juan" / "logo.png"
    assert destino.read_bytes() == b"\x89PNG fake"


def test_copiar_logo_rechaza_no_png(tmp_path):
    origen = tmp_path / "logo.jpg"
    origen.write_bytes(b"x")

    with pytest.raises(ValueError, match=".png"):
        script_negocio.copiar_logo("barberia-juan", origen)


# --- crear_usuario_negocio ---


def test_crear_usuario_normaliza_email_y_hashea(db):
    crear_negocio(db, "barberia-juan", **DATOS)

    usuario = crear_usuario_negocio(
        db, "barberia-juan", "  Juan@Correo.CL ", "Juan", "dueno", "clave-segura"
    )

    assert usuario.email == "juan@correo.cl"
    assert verificar(db.get(UsuarioNegocio, usuario.id).hash_password, "clave-segura")


@pytest.mark.parametrize(
    ("slug", "email", "rol", "password", "mensaje"),
    [
        ("no-existe", "a@b.cl", "empleado", "clave-segura", "No existe"),
        ("barberia-juan", "sin-arroba", "empleado", "clave-segura", "Correo"),
        ("barberia-juan", "a@b.cl", "admin", "clave-segura", "Rol"),
        ("barberia-juan", "a@b.cl", "empleado", "corta", "al menos"),
    ],
)
def test_crear_usuario_valida_datos(db, slug, email, rol, password, mensaje):
    crear_negocio(db, "barberia-juan", **DATOS)

    with pytest.raises(ValueError, match=mensaje):
        crear_usuario_negocio(db, slug, email, "Juan", rol, password)


def test_crear_usuario_email_duplicado(db):
    crear_negocio(db, "barberia-juan", **DATOS)
    crear_usuario_negocio(db, "barberia-juan", "juan@correo.cl", "Juan", "dueno", "clave-segura")

    with pytest.raises(ValueError, match="Ya existe"):
        crear_usuario_negocio(
            db, "barberia-juan", "JUAN@correo.cl", "Otro", "empleado", "clave-segura"
        )
