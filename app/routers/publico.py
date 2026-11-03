"""Páginas públicas del cliente final: registro (/n/{slug}) y pase web (/p/{serial})."""

import secrets

import segno
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from markupsafe import Markup
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SesionBD
from app.models import Cliente, Negocio
from app.plantillas import templates
from app.schemas import RegistroCliente, mensajes_de_error
from app.services.clientes import registrar_cliente
from app.services.sellos import premio_disponible, texto_sellos

router = APIRouter()

SIN_CACHE = {"Cache-Control": "no-store"}
DURACION_COOKIE = 60 * 60 * 24 * 365 * 2  # 2 años
MESES = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()


# --- helpers ---


def _negocio_activo(db: Session, slug: str) -> Negocio | None:
    return db.scalar(select(Negocio).where(Negocio.slug == slug, Negocio.activo.is_(True)))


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


def _nombre_cookie(negocio: Negocio) -> str:
    return f"pase_{negocio.slug}"


def _recordar_pase(respuesta: Response, cliente: Cliente) -> None:
    """Guarda el serial en el navegador: este teléfono vuelve a su pase desde la landing."""
    respuesta.set_cookie(
        _nombre_cookie(cliente.negocio),
        cliente.serial,
        max_age=DURACION_COOKIE,
        path=f"/n/{cliente.negocio.slug}",
        httponly=True,
        samesite="lax",
        secure=settings.env == "production",
    )


def _pase_recordado(request: Request, db: Session, negocio: Negocio) -> Cliente | None:
    serial = request.cookies.get(_nombre_cookie(negocio))
    if not serial:
        return None
    cliente = _cliente_por_serial(db, serial)
    return cliente if cliente and cliente.negocio_id == negocio.id else None


def _registro(
    request: Request,
    negocio: Negocio,
    *,
    valores: dict | None = None,
    errores: list[str] | None = None,
    mi_pase: Cliente | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "publico/registro.html",
        {
            "negocio": negocio,
            "valores": valores or {},
            "errores": errores or [],
            "mi_pase": mi_pase,
            "meses": MESES,
        },
        status_code=status_code,
        headers=SIN_CACHE,
    )


# --- registro ---


@router.get("/n/{slug}", response_class=HTMLResponse)
def landing(request: Request, slug: str, db: SesionBD, nuevo: bool = False):
    negocio = _negocio_activo(db, slug)
    if negocio is None:
        return _no_encontrado(request)
    mi_pase = None if nuevo else _pase_recordado(request, db, negocio)
    return _registro(request, negocio, mi_pase=mi_pase)


@router.post("/n/{slug}", response_class=HTMLResponse)
async def registrar(request: Request, slug: str, db: SesionBD):
    negocio = _negocio_activo(db, slug)
    if negocio is None:
        return _no_encontrado(request)

    formulario = await request.form()
    valores = {k: v for k, v in formulario.items() if isinstance(v, str)}
    try:
        # El checkbox llega como "si" solo si está marcado.
        datos = RegistroCliente(
            **(valores | {"consentimiento": valores.get("consentimiento") == "si"})
        )
    except ValidationError as e:
        return _registro(
            request, negocio, valores=valores, errores=mensajes_de_error(e), status_code=400
        )

    cliente, es_nuevo = registrar_cliente(
        db, negocio, **datos.model_dump(exclude={"consentimiento"})
    )

    # Un contacto ya inscrito solo recupera su pase desde el navegador que lo registró:
    # si no, cualquiera que conozca un teléfono ajeno podría ver (y canjear) esa tarjeta.
    serial_recordado = request.cookies.get(_nombre_cookie(negocio), "")
    if es_nuevo or secrets.compare_digest(serial_recordado, cliente.serial):
        respuesta = RedirectResponse(f"/p/{cliente.serial}", status_code=303)
        _recordar_pase(respuesta, cliente)
        return respuesta

    return templates.TemplateResponse(
        request, "publico/ya_inscrito.html", {"negocio": negocio}, headers=SIN_CACHE
    )


@router.get("/privacidad", response_class=HTMLResponse)
def privacidad(request: Request):
    return templates.TemplateResponse(request, "publico/privacidad.html")


# --- pase web ---


@router.get("/p/{serial}", response_class=HTMLResponse)
def pase(request: Request, serial: str, db: SesionBD):
    cliente = _cliente_por_serial(db, serial)
    if cliente is None:
        return _no_encontrado(request)
    respuesta = templates.TemplateResponse(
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
    # Quien abre su pase (ej. escaneándolo en un teléfono nuevo) queda recordado.
    _recordar_pase(respuesta, cliente)
    return respuesta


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
