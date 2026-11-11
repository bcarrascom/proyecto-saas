"""Configuración de Jinja2 y helpers disponibles en todas las plantillas."""

from pathlib import Path

from fastapi.templating import Jinja2Templates

from app.auth import token_csrf
from app.models import Negocio

DIR_APP = Path(__file__).resolve().parent
DIR_STATIC = DIR_APP / "static"
DIR_ASSETS_NEGOCIOS = DIR_APP.parent / "assets" / "negocios"

templates = Jinja2Templates(directory=DIR_APP / "templates")


def logo_url(negocio: Negocio) -> str | None:
    """URL del logo del negocio, o None si no tiene (la tarjeta muestra sus iniciales)."""
    if (DIR_ASSETS_NEGOCIOS / negocio.slug / "logo.png").is_file():
        return f"/assets/negocios/{negocio.slug}/logo.png"
    return None


def iniciales(nombre: str) -> str:
    palabras = [p for p in nombre.split() if p[0].isalnum()]
    return "".join(p[0] for p in palabras[:2]).upper()


def columnas_sellos(total: int) -> int:
    """Columnas de la grilla de sellos: una fila si son pocos, dos filas parejas si son más."""
    if total <= 6:
        return total
    return min((total + 1) // 2, 6)


templates.env.globals.update(
    logo_url=logo_url, iniciales=iniciales, columnas_sellos=columnas_sellos, csrf=token_csrf
)
