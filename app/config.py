from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración leída desde variables de entorno (o .env en local)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"
    base_url: str = "http://localhost:8000"
    database_url: str = "postgresql+psycopg://app:app@localhost:5432/fidelizacion"
    secret_key: str = ""


settings = Settings()
