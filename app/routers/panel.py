"""Panel del negocio (cajero): login y pantalla principal."""

from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.auth import (
    CsrfValido,
    UsuarioActual,
    autenticar,
    cerrar_sesion,
    iniciar_sesion,
    usuario_en_sesion,
)
from app.db import SesionBD
from app.plantillas import templates

router = APIRouter(prefix="/panel")

# El panel muestra datos de clientes: que ningún navegador ni proxy lo guarde en caché.
SIN_CACHE = {"Cache-Control": "no-store"}


def _login(request: Request, *, email: str = "", error: str | None = None, status_code=200):
    return templates.TemplateResponse(
        request,
        "panel/login.html",
        {"email": email, "error": error},
        status_code=status_code,
        headers=SIN_CACHE,
    )


@router.get("/login", response_class=HTMLResponse)
def login(request: Request, db: SesionBD):
    if usuario_en_sesion(request, db):
        return RedirectResponse("/panel", status_code=303)
    return _login(request)


@router.post("/login", response_class=HTMLResponse, dependencies=[CsrfValido])
def entrar(
    request: Request,
    db: SesionBD,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
):
    usuario = autenticar(db, email, password)
    if usuario is None:
        # Mensaje único: no revela si el correo existe o si la cuenta está desactivada.
        return _login(
            request, email=email, error="Correo o contraseña incorrectos.", status_code=400
        )
    iniciar_sesion(request, usuario)
    return RedirectResponse("/panel", status_code=303)


@router.post("/salir", dependencies=[CsrfValido])
def salir(request: Request):
    cerrar_sesion(request)
    return RedirectResponse("/panel/login", status_code=303)


@router.get("", response_class=HTMLResponse)
def inicio(request: Request, usuario: UsuarioActual):
    return templates.TemplateResponse(
        request,
        "panel/inicio.html",
        {"usuario": usuario, "negocio": usuario.negocio},
        headers=SIN_CACHE,
    )
