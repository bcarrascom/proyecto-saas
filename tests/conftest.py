import os
from pathlib import Path

# La BD de test se fija ANTES de importar la app: settings y engine se crean al importar.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://app:app@localhost:5432/fidelizacion_test"
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, make_url, text  # noqa: E402

from alembic import command  # noqa: E402
from app.db import Base, SessionLocal  # noqa: E402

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
