import os
import re
from pathlib import Path

# La BD de test se fija ANTES de importar la app: settings y engine se crean al importar.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://app:app@localhost:5432/fidelizacion_test"
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, make_url, text  # noqa: E402

from alembic import command  # noqa: E402
from app.auth import hashear  # noqa: E402
from app.db import Base, SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Negocio, UsuarioNegocio  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def bd_test():
    """Crea la BD de test si no existe y la deja en la última migración."""
    url = make_url(TEST_DATABASE_URL)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        existe = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}
        )
        if not existe:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ / "alembic"))
    command.upgrade(config, "head")


@pytest.fixture
def db(bd_test):
    """Sesión limpia por test. El servicio hace commit, así que se limpia con TRUNCATE."""
    with SessionLocal() as sesion:
        yield sesion
    tablas = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with SessionLocal() as sesion:
        sesion.execute(text(f"TRUNCATE {tablas} RESTART IDENTITY CASCADE"))
        sesion.commit()


# --- panel: negocio, usuario y navegador con sesión (tests de auth y del panel) ---

PASSWORD_CAJERO = "clave-del-cajero-123"
_REGEX_CSRF = re.compile(r'name="csrf" value="([^"]+)"')


@pytest.fixture
def navegador():
    """Un TestClient nuevo por test: cada uno con sus propias cookies, como un teléfono distinto."""
    return TestClient(app)


@pytest.fixture
def local(db) -> Negocio:
    n = Negocio(
        slug="barberia-centro",
        nombre="Barbería Centro",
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
def cajero(db, local) -> UsuarioNegocio:
    u = UsuarioNegocio(
        negocio_id=local.id,
        email="cajero@barberia.cl",
        nombre="Pedro",
        rol="empleado",
        hash_password=hashear(PASSWORD_CAJERO),
    )
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def encargado(db, local) -> UsuarioNegocio:
    u = UsuarioNegocio(
        negocio_id=local.id,
        email="encargado@barberia.cl",
        nombre="Marcela",
        rol="administrador",
        hash_password=hashear(PASSWORD_CAJERO),
    )
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def dueno(db, local) -> UsuarioNegocio:
    u = UsuarioNegocio(
        negocio_id=local.id,
        email="dueno@barberia.cl",
        nombre="Rosa",
        rol="dueno",
        hash_password=hashear(PASSWORD_CAJERO),
    )
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def csrf():
    """csrf(navegador, url): abre la página y devuelve el token CSRF de su formulario."""

    def _csrf(navegador: TestClient, url: str = "/panel/login") -> str:
        return _REGEX_CSRF.search(navegador.get(url).text).group(1)

    return _csrf


@pytest.fixture
def entrar(csrf):
    """entrar(navegador, email, password): hace el login completo y devuelve la respuesta."""

    def _entrar(navegador: TestClient, email: str, password: str = PASSWORD_CAJERO):
        token = csrf(navegador)
        return navegador.post(
            "/panel/login",
            data={"csrf": token, "email": email, "password": password},
            follow_redirects=False,
        )

    return _entrar


@pytest.fixture
def con_sesion(navegador, cajero, entrar) -> TestClient:
    """Navegador con la sesión del cajero ya iniciada."""
    assert entrar(navegador, cajero.email).status_code == 303
    return navegador


@pytest.fixture
def con_sesion_dueno(navegador, dueno, entrar) -> TestClient:
    """Navegador con la sesión del dueño (no combinar con con_sesion: es el mismo navegador)."""
    assert entrar(navegador, dueno.email).status_code == 303
    return navegador


@pytest.fixture
def con_sesion_encargado(navegador, encargado, entrar) -> TestClient:
    """Navegador con la sesión del administrador ya iniciada."""
    assert entrar(navegador, encargado.email).status_code == 303
    return navegador
