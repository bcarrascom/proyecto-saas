"""Lista de servicios del negocio (permiso editar_servicios; por defecto, desde administrador).

Cada acción es un POST que redirige de vuelta a la lista (POST → redirect → GET), con un aviso
guardado en la sesión. Todas operan solo sobre servicios del negocio del usuario.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.auth import SesionYCsrf, con_permiso
from app.db import SesionBD
from app.models import UsuarioNegocio
from app.plantillas import SIN_CACHE, templates
from app.services import servicios
from app.services.servicios import ErrorServicios

router = APIRouter(prefix="/dueno/servicios")

PuedeEditarServicios = Annotated[UsuarioNegocio, Depends(con_permiso("editar_servicios"))]

SESION_AVISO = "aviso_servicios"
URL = "/dueno/servicios"


@router.get("", response_class=HTMLResponse)
def lista(request: Request, usuario: PuedeEditarServicios, db: SesionBD):
    return templates.TemplateResponse(
        request,
        "dueno/servicios.html",
        {
            "usuario": usuario,
            "negocio": usuario.negocio,
            "seccion": "servicios",
            "activos": servicios.activos(db, usuario.negocio_id),
            "desactivados": servicios.desactivados(db, usuario.negocio_id),
            "aviso": request.session.pop(SESION_AVISO, None),
            "largo_maximo": servicios.LARGO_MAXIMO,
        },
        headers=SIN_CACHE,
    )


@router.post("", dependencies=SesionYCsrf)
def agregar(
    request: Request,
    usuario: PuedeEditarServicios,
    db: SesionBD,
    nombre: Annotated[str, Form()] = "",
):
    return _hacer(
        request,
        lambda: servicios.agregar(db, usuario.negocio_id, nombre),
        lambda s: f"«{s.nombre}» agregado",
    )


@router.post("/{servicio_id}/nombre", dependencies=SesionYCsrf)
def renombrar(
    request: Request,
    servicio_id: int,
    usuario: PuedeEditarServicios,
    db: SesionBD,
    nombre: Annotated[str, Form()] = "",
):
    return _hacer(
        request,
        lambda: servicios.renombrar(db, usuario.negocio_id, servicio_id, nombre),
        lambda s: f"Ahora se llama «{s.nombre}»",
    )


@router.post("/{servicio_id}/mover", dependencies=SesionYCsrf)
def mover(
    request: Request,
    servicio_id: int,
    usuario: PuedeEditarServicios,
    db: SesionBD,
    direccion: Annotated[str, Form()] = "",
):
    # Sin aviso al ordenar: el cambio se ve en la lista y un mensaje por flecha estorba.
    return _hacer(
        request, lambda: servicios.mover(db, usuario.negocio_id, servicio_id, direccion), None
    )


@router.post("/{servicio_id}/activo", dependencies=SesionYCsrf)
def cambiar_activo(
    request: Request,
    servicio_id: int,
    usuario: PuedeEditarServicios,
    db: SesionBD,
    activo: Annotated[str, Form()] = "",
):
    def mensaje(s):
        if s.activo:
            return f"«{s.nombre}» volvió a la lista del cajero"
        return f"«{s.nombre}» desactivado: ya no aparece al sumar sellos"

    return _hacer(
        request,
        lambda: servicios.cambiar_activo(db, usuario.negocio_id, servicio_id, activo == "si"),
        mensaje,
    )


def _hacer(request: Request, accion, mensaje) -> RedirectResponse:
    try:
        resultado = accion()
    except ErrorServicios as e:
        request.session[SESION_AVISO] = {"tipo": "error", "titulo": str(e)}
    else:
        if mensaje:
            request.session[SESION_AVISO] = {"tipo": "ok", "titulo": mensaje(resultado)}
    return RedirectResponse(URL, status_code=303)
