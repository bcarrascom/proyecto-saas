"""Panel del negocio (cajero): login, escáner/búsqueda y ficha del cliente."""

from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import (
    CsrfValido,
    SesionYCsrf,
    UsuarioActual,
    autenticar,
    cerrar_sesion,
    iniciar_sesion,
    usuario_en_sesion,
)
from app.config import settings
from app.db import SesionBD
from app.models import Cliente, UsuarioNegocio
from app.permisos import puede
from app.plantillas import SIN_CACHE, qr_svg, templates
from app.services import sellos, servicios
from app.services.clientes import buscar_existente, normalizar_email, normalizar_telefono

router = APIRouter(prefix="/panel")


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


def _inicio(
    request: Request, usuario: UsuarioNegocio, *, busqueda: str = "", error: str | None = None
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "panel/inicio.html",
        {"usuario": usuario, "negocio": usuario.negocio, "busqueda": busqueda, "error": error},
        headers=SIN_CACHE,
    )


@router.get("", response_class=HTMLResponse)
def inicio(request: Request, usuario: UsuarioActual):
    return _inicio(request, usuario)


# POST y no GET: el teléfono o correo no debe quedar en la URL (historial, logs del servidor).
@router.post("/buscar", response_class=HTMLResponse, dependencies=SesionYCsrf)
def buscar(
    request: Request,
    db: SesionBD,
    usuario: UsuarioActual,
    busqueda: Annotated[str, Form()] = "",
):
    """Busca por celular o correo exacto (normalizado igual que en el registro).

    Coincidencia exacta a propósito: el cajero no puede listar clientes por fragmentos.
    Como ambos son únicos por negocio, hay a lo más un resultado y se va directo a su ficha.
    """
    texto = busqueda.strip()
    try:
        if "@" in texto:
            telefono, email = None, normalizar_email(texto)
        else:
            telefono, email = normalizar_telefono(texto), None
    except ValueError:
        return _inicio(
            request,
            usuario,
            busqueda=texto,
            error="Escribe un celular (ej. 9 1234 5678) o un correo completo.",
        )

    cliente = buscar_existente(db, usuario.negocio_id, telefono, email)
    if cliente is None:
        dato = "ese correo" if email else "ese celular"
        return _inicio(
            request,
            usuario,
            busqueda=texto,
            error=f"No hay ningún cliente con {dato}. Puede inscribirse con el QR del local.",
        )
    return _a_ficha(cliente)


# --- ficha del cliente ---

# Mensaje que sobrevive a la redirección después de un POST (patrón POST → redirect → GET).
SESION_AVISO = "aviso"


def _cliente_del_negocio(db: Session, usuario: UsuarioNegocio, serial: str) -> Cliente | None:
    # Filtrar por negocio aquí: un QR de otro local da "no encontrado", sin revelar que existe.
    return db.scalar(
        select(Cliente).where(Cliente.serial == serial, Cliente.negocio_id == usuario.negocio_id)
    )


def _no_encontrado(request: Request, usuario: UsuarioNegocio) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "panel/no_encontrado.html",
        {"usuario": usuario, "negocio": usuario.negocio},
        status_code=404,
        headers=SIN_CACHE,
    )


def _avisar(request: Request, cliente: Cliente, tipo: str, titulo: str, detalle: str = "") -> None:
    request.session[SESION_AVISO] = {
        "serial": cliente.serial,
        "tipo": tipo,  # "ok" | "error"
        "titulo": titulo,
        "detalle": detalle,
    }


def _a_ficha(cliente: Cliente) -> RedirectResponse:
    return RedirectResponse(f"/panel/cliente/{cliente.serial}", status_code=303)


def _sin_permiso(request: Request, cliente: Cliente, accion: str) -> RedirectResponse:
    # La ficha ya no muestra el botón; esto cubre un formulario viejo o armado a mano.
    _avisar(request, cliente, "error", f"No se {accion}", "Tu rol no tiene permiso para hacerlo.")
    return _a_ficha(cliente)


@router.get("/cliente/{serial}", response_class=HTMLResponse)
def ficha(request: Request, serial: str, db: SesionBD, usuario: UsuarioActual):
    cliente = _cliente_del_negocio(db, usuario, serial)
    if cliente is None:
        return _no_encontrado(request, usuario)

    aviso = request.session.pop(SESION_AVISO, None)
    if aviso and aviso.get("serial") != cliente.serial:
        aviso = None  # era de otro cliente: no mostrarlo aquí
    # El historial se consulta solo si se va a mostrar (por defecto, desde administrador).
    historial = sellos.historial(db, cliente) if puede(usuario, "ver_historial") else None

    return templates.TemplateResponse(
        request,
        "panel/cliente.html",
        {
            "usuario": usuario,
            "negocio": usuario.negocio,
            "cliente": cliente,
            "aviso": aviso,
            "lleno": sellos.premio_disponible(cliente),
            "cooldown": sellos.minutos_de_cooldown(db, cliente),
            "ultima_visita": sellos.ultima_visita(db, cliente),
            "servicios": servicios.activos(db, usuario.negocio_id),
            "historial": historial,
            # Para recuperar el pase en un teléfono nuevo (ver decisión C en PROGRESO.md).
            "qr_pase": qr_svg(f"{settings.base_url}/p/{cliente.serial}"),
        },
        headers=SIN_CACHE,
    )


@router.post("/cliente/{serial}/sello", dependencies=SesionYCsrf)
def sumar_sello(
    request: Request,
    serial: str,
    db: SesionBD,
    usuario: UsuarioActual,
    forzar: Annotated[str, Form()] = "",
    servicio: Annotated[str, Form()] = "",
):
    cliente = _cliente_del_negocio(db, usuario, serial)
    if cliente is None:
        return _no_encontrado(request, usuario)
    forzado = forzar == "si"
    if not puede(usuario, "forzar_sello" if forzado else "sumar_sello"):
        return _sin_permiso(request, cliente, "sumó el sello")
    try:
        transaccion = sellos.sumar_sello(
            db, cliente.id, usuario, forzar=forzado, servicio_id=_servicio_id(servicio)
        )
    except sellos.ErrorSellos as e:
        _avisar(request, cliente, "error", "No se sumó el sello", str(e))
        return _a_ficha(cliente)

    titulo = "Sello forzado" if transaccion.tipo == "ajuste" else "Sello sumado"
    if transaccion.servicio:
        titulo += f" · {transaccion.servicio.nombre}"
    if sellos.premio_disponible(cliente):
        detalle = "¡Completó la tarjeta! Ya puede canjear su premio."
    else:
        detalle = f"Ahora tiene {sellos.texto_sellos(cliente)} sellos."
    _avisar(request, cliente, "ok", titulo, detalle)
    return _a_ficha(cliente)


def _servicio_id(valor: str) -> int | None:
    """Campo `servicio` del formulario: el id, o vacío / "otro" para un sello sin servicio.

    Un valor que no es un número cuenta como un servicio que no existe (sellos lo rechaza),
    no como "sin servicio": así un formulario roto no suma un sello sin clasificar.
    """
    valor = valor.strip()
    if valor in ("", "otro"):
        return None
    # isascii: "²" pasa isdigit() pero int() lo rechaza. El largo evita desbordar el INTEGER.
    es_id = valor.isascii() and valor.isdigit() and len(valor) <= 9
    return int(valor) if es_id else 0


@router.post("/cliente/{serial}/canje", dependencies=SesionYCsrf)
def canjear(request: Request, serial: str, db: SesionBD, usuario: UsuarioActual):
    cliente = _cliente_del_negocio(db, usuario, serial)
    if cliente is None:
        return _no_encontrado(request, usuario)
    if not puede(usuario, "canjear"):
        return _sin_permiso(request, cliente, "canjeó")
    try:
        sellos.canjear(db, cliente.id, usuario)
    except sellos.ErrorSellos as e:
        _avisar(request, cliente, "error", "No se canjeó", str(e))
        return _a_ficha(cliente)

    _avisar(
        request,
        cliente,
        "ok",
        "Premio canjeado",
        f"Entrégale: {usuario.negocio.descripcion_premio}",
    )
    return _a_ficha(cliente)
