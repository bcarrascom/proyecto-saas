"""Configuración de Jinja2 y helpers disponibles en todas las plantillas."""

import unicodedata
from datetime import UTC, datetime
from pathlib import Path

import segno
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

from app.auth import token_csrf
from app.config import ZONA_CHILE
from app.models import Negocio
from app.permisos import puede

DIR_APP = Path(__file__).resolve().parent
DIR_STATIC = DIR_APP / "static"
DIR_ASSETS_NEGOCIOS = DIR_APP.parent / "assets" / "negocios"

templates = Jinja2Templates(directory=DIR_APP / "templates")

# Páginas con datos de clientes: que ningún navegador ni proxy las guarde en caché.
SIN_CACHE = {"Cache-Control": "no-store"}

MESES_CORTOS = "ene feb mar abr may jun jul ago sep oct nov dic".split()
MESES = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()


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


def qr_svg(texto: str) -> Markup:
    """QR como SVG inline, generado en el servidor (no depende de JS ni de un CDN)."""
    svg = segno.make(texto, error="m").svg_inline(scale=1, border=2, omitsize=True)
    return Markup(svg)


def ocultar_telefono(telefono: str | None) -> str | None:
    """'+56912345678' → '+56 9 •••• 5678': el cajero confirma el número sin verlo completo."""
    if not telefono:
        return None
    return f"{telefono[:3]} {telefono[3]} •••• {telefono[-4:]}"


def ocultar_email(email: str | None) -> str | None:
    """'camila@gmail.com' → 'c•••@gmail.com'."""
    if not email or "@" not in email:
        return None
    usuario, dominio = email.split("@", 1)
    return f"{usuario[0]}•••@{dominio}"


def formatear_telefono(telefono: str | None) -> str | None:
    """'+56912345678' → '+56 9 1234 5678' (completo: solo con el permiso ver_contacto_completo)."""
    if not telefono:
        return None
    if len(telefono) == 12 and telefono.startswith("+569"):
        return f"{telefono[:3]} {telefono[3]} {telefono[4:8]} {telefono[8:]}"
    return telefono


def para_buscar(texto: str) -> str:
    """'Constanza Álvarez' → 'constanza alvarez'. dueno.js normaliza igual lo que se escribe."""
    sin_tildes = unicodedata.normalize("NFD", texto)
    return "".join(c for c in sin_tildes if not unicodedata.combining(c)).lower()


def miles(numero: int) -> str:
    """1284 → '1.284' (separador de miles chileno)."""
    return f"{numero:,}".replace(",", ".")


def hace(fecha: datetime | None, ahora: datetime | None = None) -> str:
    """Tiempo transcurrido en lenguaje simple: 'hace 5 min', 'ayer', '3 nov'."""
    if fecha is None:
        return "nunca"
    ahora = ahora or datetime.now(UTC)
    minutos = int((ahora - fecha).total_seconds() // 60)
    if minutos < 1:
        return "recién"
    if minutos < 60:
        return f"hace {minutos} min"
    if minutos < 24 * 60:
        return f"hace {minutos // 60} h"
    dias = (ahora.astimezone(ZONA_CHILE).date() - fecha.astimezone(ZONA_CHILE).date()).days
    if dias == 1:
        return "ayer"
    if dias < 7:
        return f"hace {dias} días"
    local = fecha.astimezone(ZONA_CHILE)
    return f"{local.day} {MESES_CORTOS[local.month - 1]}"


def fecha_hora(fecha: datetime, ahora: datetime | None = None) -> str:
    """'24 dic, 15:30' en hora de Chile; con el año si no es el actual ('24 dic 2025, 15:30')."""
    local = fecha.astimezone(ZONA_CHILE)
    anio_actual = (ahora or datetime.now(UTC)).astimezone(ZONA_CHILE).year
    anio = f" {local.year}" if local.year != anio_actual else ""
    return f"{local.day} {MESES_CORTOS[local.month - 1]}{anio}, {local:%H:%M}"


templates.env.globals.update(
    logo_url=logo_url,
    iniciales=iniciales,
    columnas_sellos=columnas_sellos,
    csrf=token_csrf,
    puede=puede,
    ocultar_telefono=ocultar_telefono,
    ocultar_email=ocultar_email,
    formatear_telefono=formatear_telefono,
    para_buscar=para_buscar,
    hace=hace,
    fecha_hora=fecha_hora,
    MESES=MESES,
    MESES_CORTOS=MESES_CORTOS,
)
templates.env.filters["miles"] = miles
