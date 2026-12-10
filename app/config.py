from zoneinfo import ZoneInfo

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Solo para desarrollo local: en producción la app no arranca sin una SECRET_KEY real.
CLAVE_DESARROLLO = "solo-desarrollo-no-usar-en-produccion"

# Hora de los locales (Chile). Todo lo que sea "hoy", "este mes" o "por día" se calcula en esta
# zona, nunca con un offset fijo: Chile cambia de hora dos veces al año.
ZONA_CHILE = ZoneInfo("America/Santiago")


class Settings(BaseSettings):
    """Configuración leída desde variables de entorno (o .env en local)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"
    base_url: str = "http://localhost:8000"
    database_url: str = "postgresql+psycopg://app:app@localhost:5432/fidelizacion"
    secret_key: str = ""

    @field_validator("database_url")
    @classmethod
    def _con_driver_psycopg(cls, url: str) -> str:
        # Railway (y la mayoría de los hostings) entrega "postgresql://..." o "postgres://...".
        # Sin driver explícito SQLAlchemy buscaría psycopg2, que no usamos: se fuerza psycopg 3.
        for prefijo in ("postgres://", "postgresql://"):
            if url.startswith(prefijo):
                return "postgresql+psycopg://" + url.removeprefix(prefijo)
        return url

    @model_validator(mode="after")
    def _secret_key_en_produccion(self):
        # Con la clave se firman las cookies de sesión: si es débil, cualquiera puede fabricar una.
        if self.env == "production" and len(self.secret_key) < 32:
            raise ValueError(
                "SECRET_KEY debe tener al menos 32 caracteres en producción "
                '(generar con: python -c "import secrets; print(secrets.token_urlsafe(48))").'
            )
        return self

    @property
    def es_produccion(self) -> bool:
        return self.env == "production"

    @property
    def clave_sesion(self) -> str:
        return self.secret_key or CLAVE_DESARROLLO


settings = Settings()
