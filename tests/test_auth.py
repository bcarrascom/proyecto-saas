from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import auth
from app.auth import ZONA_CHILE, proximo_corte
from app.config import Settings
from app.main import app

MENSAJE_ERROR = "Correo o contraseña incorrectos."


def chile(*args) -> datetime:
    return datetime(*args, tzinfo=ZONA_CHILE)


@pytest.fixture
def reloj(monkeypatch):
    """reloj(dt): fija la hora que ve app.auth (para simular el paso de los días)."""

    def _fijar(dt: datetime):
        monkeypatch.setattr(auth, "_ahora", lambda: dt.astimezone(UTC))

    return _fijar


# --- vencimiento de la sesión: lunes 04:00 hora de Chile ---


@pytest.mark.parametrize(
    ("inicio", "corte"),
    [
        (chile(2026, 11, 11, 15, 0), chile(2026, 11, 16, 4, 0)),  # miércoles → lunes siguiente
        (chile(2026, 11, 15, 23, 0), chile(2026, 11, 16, 4, 0)),  # domingo → al otro día
        (chile(2026, 11, 16, 3, 59), chile(2026, 11, 16, 4, 0)),  # lunes antes del corte
        (chile(2026, 11, 16, 4, 0), chile(2026, 11, 23, 4, 0)),  # lunes justo en el corte
        (chile(2026, 11, 16, 10, 0), chile(2026, 11, 23, 4, 0)),  # lunes después del corte
    ],
)
def test_proximo_corte(inicio, corte):
    assert proximo_corte(inicio) == corte


@pytest.mark.parametrize(
    "inicio",
    [
        chile(2026, 4, 3, 12, 0),  # semana en que Chile pasa a horario de invierno
        chile(2026, 9, 4, 12, 0),  # semana en que Chile pasa a horario de verano
    ],
)
def test_corte_sigue_a_las_4_con_cambio_de_hora(inicio):
    corte = proximo_corte(inicio.astimezone(UTC))
    # Ida y vuelta por UTC: la hora absoluta corresponde de verdad a las 04:00 locales.
    local = corte.astimezone(UTC).astimezone(ZONA_CHILE)
    assert (local.weekday(), local.hour, local.minute) == (0, 4, 0)


def test_sesion_vence_el_lunes_a_las_4(reloj, navegador, cajero, entrar):
    reloj(chile(2026, 11, 11, 15, 0))  # miércoles
    entrar(navegador, cajero.email)

    reloj(chile(2026, 11, 16, 3, 59))
    assert navegador.get("/panel", follow_redirects=False).status_code == 200

    reloj(chile(2026, 11, 16, 4, 0))
    r = navegador.get("/panel", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/panel/login"

    # Aunque el reloj "volviera atrás", la sesión ya se borró: no revive.
    reloj(chile(2026, 11, 16, 3, 0))
    assert navegador.get("/panel", follow_redirects=False).status_code == 303


# --- login ---


def test_panel_sin_sesion_redirige_al_login(navegador):
    r = navegador.get("/panel", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/panel/login"


def test_login_correcto(navegador, cajero, entrar):
    r = entrar(navegador, cajero.email)
    assert r.status_code == 303
    assert r.headers["location"] == "/panel"

    r = navegador.get("/panel")
    assert r.status_code == 200
    assert "Pedro" in r.text
    assert "Barbería Centro" in r.text
    assert r.headers["cache-control"] == "no-store"


def test_login_ignora_mayusculas_y_espacios_del_correo(navegador, cajero, entrar):
    assert entrar(navegador, "  Cajero@Barberia.CL ").status_code == 303


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("cajero@barberia.cl", "clave-equivocada"),
        ("nadie@barberia.cl", "clave-del-cajero-123"),
        ("", ""),
    ],
)
def test_login_incorrecto_da_mensaje_unico(navegador, cajero, entrar, email, password):
    r = entrar(navegador, email, password)
    assert r.status_code == 400
    assert MENSAJE_ERROR in r.text
    assert navegador.get("/panel", follow_redirects=False).status_code == 303


@pytest.mark.parametrize("desactivar", ["usuario", "negocio"])
def test_login_rechaza_inactivos(db, navegador, cajero, local, entrar, desactivar):
    (cajero if desactivar == "usuario" else local).activo = False
    db.commit()
    r = entrar(navegador, cajero.email)
    assert r.status_code == 400
    assert MENSAJE_ERROR in r.text


def test_desactivar_usuario_lo_saca_de_inmediato(db, con_sesion, cajero):
    assert con_sesion.get("/panel", follow_redirects=False).status_code == 200
    cajero.activo = False
    db.commit()
    assert con_sesion.get("/panel", follow_redirects=False).status_code == 303


def test_login_con_sesion_iniciada_va_al_panel(con_sesion):
    r = con_sesion.get("/panel/login", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/panel"


def test_cookie_de_sesion(navegador, cajero, entrar):
    cookie = entrar(navegador, cajero.email).headers["set-cookie"].lower()
    assert cookie.startswith("sesion=")
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


# --- CSRF ---


@pytest.mark.parametrize("token", [None, "", "token-inventado"])
def test_login_sin_csrf_valido_se_rechaza(navegador, cajero, csrf, token):
    csrf(navegador)  # el navegador ya tiene sesión anónima con su token
    datos = {"email": cajero.email, "password": "clave-del-cajero-123"}
    if token is not None:
        datos["csrf"] = token
    r = navegador.post("/panel/login", data=datos, follow_redirects=False)
    assert r.status_code == 403
    assert "expiró" in r.text
    assert navegador.get("/panel", follow_redirects=False).status_code == 303


def test_el_token_de_otro_navegador_no_sirve(navegador, cajero, csrf):
    atacante = TestClient(app)
    token_ajeno = csrf(atacante)
    csrf(navegador)
    r = navegador.post(
        "/panel/login",
        data={"csrf": token_ajeno, "email": cajero.email, "password": "clave-del-cajero-123"},
        follow_redirects=False,
    )
    assert r.status_code == 403


def test_login_renueva_el_token_csrf(navegador, cajero, csrf, entrar):
    antes = csrf(navegador)
    entrar(navegador, cajero.email)
    assert csrf(navegador, "/panel") != antes


# --- salir ---


def test_salir_cierra_la_sesion(con_sesion, csrf):
    token = csrf(con_sesion, "/panel")
    r = con_sesion.post("/panel/salir", data={"csrf": token}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/panel/login"
    assert con_sesion.get("/panel", follow_redirects=False).status_code == 303


def test_salir_sin_csrf_no_cierra_la_sesion(con_sesion):
    # Evita que otra página saque al cajero con un formulario oculto.
    assert con_sesion.post("/panel/salir", follow_redirects=False).status_code == 403
    assert con_sesion.get("/panel", follow_redirects=False).status_code == 200


# --- configuración ---


def test_produccion_exige_secret_key_larga():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, env="production", secret_key="corta")
    assert Settings(_env_file=None, env="production", secret_key="x" * 48).es_produccion
    # En desarrollo se permite vacía (usa una clave fija solo para local).
    assert Settings(_env_file=None, env="development", secret_key="").clave_sesion
