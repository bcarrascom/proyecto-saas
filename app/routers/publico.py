"""Páginas públicas del cliente final: pase web (/p/{serial})."""

import segno
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse
from markupsafe import Markup
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SesionBD
from app.models import Cliente, Negocio
from app.plantillas import templates
from app.services.sellos import premio_disponible, texto_sellos

router = APIRouter()

SIN_CACHE = {"Cache-Control": "no-store"}


def _cliente_por_serial(db: Session, serial: str) -> Cliente | None:
    return db.scalar(
        select(Cliente).join(Negocio).where(Cliente.serial == serial, Negocio.activo.is_(True))
    )


def _no_encontrado(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "publico/no_encontrado.html", status_code=404)


def _qr_svg(serial: str) -> Markup:
    # Solo el serial va en el QR: nunca datos personales (sección 5).
    svg = segno.make(serial, error="m").svg_inline(scale=1, border=2, omitsize=True)
    return Markup(svg)


@router.get("/p/{serial}", response_class=HTMLResponse)
def pase(request: Request, serial: str, db: SesionBD):
    cliente = _cliente_por_serial(db, serial)
    if cliente is None:
        return _no_encontrado(request)
    return templates.TemplateResponse(
        request,
        "publico/pase.html",
        {
            "cliente": cliente,
            "negocio": cliente.negocio,
            "qr": _qr_svg(cliente.serial),
            "version": cliente.pase_actualizado_en.isoformat(),
        },
        headers=SIN_CACHE,
    )


@router.get("/p/{serial}/estado")
def estado_pase(serial: str, db: SesionBD) -> JSONResponse:
    """Estado mínimo del pase para el polling de la página (sin datos personales)."""
    cliente = _cliente_por_serial(db, serial)
    if cliente is None:
        return JSONResponse({"error": "no encontrado"}, status_code=404, headers=SIN_CACHE)
    return JSONResponse(
        {
            "sellos": cliente.sellos_actuales,
            "total": cliente.negocio.sellos_para_premio,
            "texto": texto_sellos(cliente),
            "premio_disponible": premio_disponible(cliente),
            "version": cliente.pase_actualizado_en.isoformat(),
        },
        headers=SIN_CACHE,
    )
