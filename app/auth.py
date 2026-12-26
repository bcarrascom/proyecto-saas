"""Autenticación del panel: contraseñas, sesión firmada (cookie) y protección CSRF.

La sesión la guarda Starlette `SessionMiddleware` en una cookie firmada (no cifrada):
solo contiene el id del usuario, el momento del login y el token CSRF, nunca datos personales.
"""

import secrets
from datetime import UTC, datetime, time, timedelta
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import ZONA_CHILE
from app.db import SesionBD
from app.models import UsuarioNegocio
from app.permisos import puede

_hasher = PasswordHasher()

# Las sesiones vencen todos los lunes a esta hora (hora de Chile): el cajero inicia sesión una
# vez por semana. A las 4 AM no hay nadie atendiendo: nadie queda afuera a mitad de turno.
HORA_CORTE = time(4, 0)
LUNES = 0

SESION_USUARIO = "usuario_id"
SESION_INICIO = "inicio_en"  # timestamp UNIX del login
SESION_CSRF = "csrf"


class NoAutenticado(Exception):
    """No hay sesión válida: main.py lo convierte en una redirección al login."""


class CsrfInvalido(Exception):
    """El formulario no trae el token CSRF de la sesión: main.py responde 403."""


class SinPermiso(Exception):
    """El usuario no tiene el permiso de la página (ej. un empleado en métricas): main.py lo
    devuelve al escáner."""


# --- contraseñas ---


def hashear(password: str) -> str:
    return _hasher.hash(password)


def verificar(hash_password: str, password: str) -> bool:
    try:
        return _hasher.verify(hash_password, password)
    except (VerificationError, InvalidHashError):
        return False


# Si el correo no existe se verifica igual contra este hash, para que el tiempo de respuesta
# no delate qué correos tienen cuenta.
_HASH_FALSO = hashear(secrets.token_urlsafe(16))


def autenticar(db: Session, email: str, password: str) -> UsuarioNegocio | None:
    """Usuario activo (de un negocio activo) con ese correo y contraseña, o None."""
    usuario = db.scalar(select(UsuarioNegocio).where(UsuarioNegocio.email == email.strip().lower()))
    if usuario is None:
        verificar(_HASH_FALSO, password)
        return None
    if not verificar(usuario.hash_password, password):
        return None
    if not (usuario.activo and usuario.negocio.activo):
        return None
    if _hasher.check_needs_rehash(usuario.hash_password):
        # Si se suben los parámetros de argon2, los hashes viejos se actualizan solos al entrar.
        usuario.hash_password = hashear(password)
        db.commit()
    return usuario


# --- sesión ---


def _ahora() -> datetime:
    """Hora actual en UTC. Los tests la reemplazan para simular el paso de los días."""
    return datetime.now(UTC)


def proximo_corte(inicio: datetime) -> datetime:
    """El lunes a las HORA_CORTE (hora de Chile) siguiente a `inicio`: ahí vence la sesión.

    La aritmética se hace en hora local, así el corte sigue siendo a las 04:00 aunque entre
    medio cambie el horario de verano/invierno.
    """
    local = inicio.astimezone(ZONA_CHILE)
    dias_hasta_lunes = (LUNES - local.weekday()) % 7
    corte = datetime.combine(
        local.date() + timedelta(days=dias_hasta_lunes), HORA_CORTE, tzinfo=ZONA_CHILE
    )
    if corte <= local:  # ya es lunes y pasó la hora: el corte es el lunes siguiente
        corte += timedelta(days=7)
    return corte


def iniciar_sesion(request: Request, usuario: UsuarioNegocio) -> None:
    # Se parte de una sesión vacía: nada de lo que hubiera antes del login sobrevive
    # (evita fijación de sesión) y el token CSRF se renueva.
    request.session.clear()
    request.session[SESION_USUARIO] = usuario.id
    request.session[SESION_INICIO] = int(_ahora().timestamp())
    request.session[SESION_CSRF] = secrets.token_urlsafe(32)


def cerrar_sesion(request: Request) -> None:
    request.session.clear()


def usuario_en_sesion(request: Request, db: Session) -> UsuarioNegocio | None:
    """Usuario de la sesión si sigue siendo válida; si no, limpia la sesión y devuelve None."""
    usuario_id = request.session.get(SESION_USUARIO)
    inicio = request.session.get(SESION_INICIO)
    if not isinstance(usuario_id, int) or not isinstance(inicio, int):
        return None

    vencida = _ahora() >= proximo_corte(datetime.fromtimestamp(inicio, UTC))
    # Se revisa en cada request: desactivar al usuario (o al negocio) lo saca de inmediato.
    usuario = None if vencida else db.get(UsuarioNegocio, usuario_id)
    if usuario is None or not (usuario.activo and usuario.negocio.activo):
        request.session.clear()
        return None
    return usuario


def usuario_actual(request: Request, db: SesionBD) -> UsuarioNegocio:
    """Dependencia de FastAPI para las rutas protegidas del panel."""
    usuario = usuario_en_sesion(request, db)
    if usuario is None:
        raise NoAutenticado()
    return usuario


# Uso en routers: `def vista(usuario: UsuarioActual): ...`
UsuarioActual = Annotated[UsuarioNegocio, Depends(usuario_actual)]


def con_permiso(permiso: str):
    """Dependencia: como usuario_actual, pero exige un permiso (ver app/permisos.py)."""

    def _usuario_con_permiso(usuario: UsuarioActual) -> UsuarioNegocio:
        if not puede(usuario, permiso):
            raise SinPermiso()
        return usuario

    return _usuario_con_permiso


# Métricas y lista de clientes (por defecto, desde administrador).
PuedeVerMetricas = Annotated[UsuarioNegocio, Depends(con_permiso("ver_metricas"))]


# --- CSRF ---


def token_csrf(request: Request) -> str:
    """Token CSRF de la sesión (lo crea si no existe). En plantillas: `csrf(request)`."""
    token = request.session.get(SESION_CSRF)
    if not isinstance(token, str):
        token = secrets.token_urlsafe(32)
        request.session[SESION_CSRF] = token
    return token


async def verificar_csrf(request: Request) -> None:
    """Dependencia para todo POST del panel: exige el campo oculto `csrf` igual al de la sesión."""
    formulario = await request.form()
    enviado = formulario.get("csrf")
    esperado = request.session.get(SESION_CSRF)
    if not (
        isinstance(enviado, str)
        and isinstance(esperado, str)
        and secrets.compare_digest(enviado, esperado)
    ):
        raise CsrfInvalido()


CsrfValido = Depends(verificar_csrf)

# Para los POST que requieren sesión: primero la sesión y después el CSRF. Así, si la sesión
# venció (ej. el corte del lunes con la pestaña abierta), el cajero va al login y no ve un 403.
# FastAPI cachea usuario_actual por request: el parámetro `usuario: UsuarioActual` lo reutiliza.
SesionYCsrf = [Depends(usuario_actual), CsrfValido]
