import pytest

from app.config import Settings


@pytest.mark.parametrize(
    "entrada",
    [
        "postgresql://u:clave@host:5432/db",  # formato de Railway
        "postgres://u:clave@host:5432/db",  # formato antiguo (Heroku y otros)
        "postgresql+psycopg://u:clave@host:5432/db",  # ya correcto: no se toca
    ],
)
def test_database_url_usa_psycopg(entrada):
    s = Settings(_env_file=None, database_url=entrada)
    assert s.database_url == "postgresql+psycopg://u:clave@host:5432/db"


def test_database_url_con_otro_driver_no_se_toca():
    # Si alguien elige otro driver a propósito, se respeta.
    url = "postgresql+asyncpg://u:clave@host/db"
    assert Settings(_env_file=None, database_url=url).database_url == url
