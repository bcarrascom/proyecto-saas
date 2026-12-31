"""Lista de servicios de cada negocio (lo que el cajero elige al sumar un sello).

Lista plana, sin precios ni categorías. Los servicios no se borran: se desactivan, para que el
historial y las métricas sigan mostrando su nombre. Los nombres se comparan sin distinguir
mayúsculas ("Corte" y "corte" son el mismo servicio).
"""

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Servicio

LARGO_MAXIMO = 40  # cabe en un botón del celular
MAXIMO_ACTIVOS = 20  # más botones que esto ya no se eligen "de un toque"


class ErrorServicios(Exception):
    """Regla de la lista de servicios; el mensaje es apto para mostrar en el panel."""


def normalizar_nombre(nombre: str) -> str:
    """Quita espacios sobrantes y valida el largo. Lanza ErrorServicios si no sirve."""
    limpio = " ".join(nombre.split())
    if not limpio:
        raise ErrorServicios("Escribe el nombre del servicio.")
    if len(limpio) > LARGO_MAXIMO:
        raise ErrorServicios(f"El nombre puede tener hasta {LARGO_MAXIMO} caracteres.")
    return limpio


def activos(db: Session, negocio_id: int) -> list[Servicio]:
    """Los servicios que ve el cajero, en el orden elegido por el negocio."""
    return list(
        db.scalars(
            select(Servicio)
            .where(Servicio.negocio_id == negocio_id, Servicio.activo)
            .order_by(Servicio.orden, Servicio.id)
        )
    )


def desactivados(db: Session, negocio_id: int) -> list[Servicio]:
    return list(
        db.scalars(
            select(Servicio)
            .where(Servicio.negocio_id == negocio_id, ~Servicio.activo)
            .order_by(func.lower(Servicio.nombre))
        )
    )


def hay_servicios(db: Session, negocio_id: int) -> bool:
    """Si el negocio definió alguna vez una lista (activa o no)."""
    primero = db.scalar(select(Servicio.id).where(Servicio.negocio_id == negocio_id).limit(1))
    return primero is not None


def agregar(db: Session, negocio_id: int, nombre: str) -> Servicio:
    """Agrega un servicio al final de la lista. Si existía desactivado, lo reactiva."""
    nombre = normalizar_nombre(nombre)
    existente = _por_nombre(db, negocio_id, nombre)
    if existente and existente.activo:
        raise ErrorServicios(f"Ya existe el servicio «{existente.nombre}».")
    _revisar_cupo(db, negocio_id)
    if existente:
        existente.activo = True
        existente.orden = _siguiente_orden(db, negocio_id)
        servicio = existente
    else:
        servicio = Servicio(
            negocio_id=negocio_id, nombre=nombre, orden=_siguiente_orden(db, negocio_id)
        )
        db.add(servicio)
    _guardar(db, nombre)
    return servicio


def asegurar(db: Session, negocio_id: int, nombres: Iterable[str]) -> list[Servicio]:
    """Deja activos estos servicios, sin duplicar los que ya existen (para los scripts).

    Se puede correr varias veces con la misma lista: no cambia nada la segunda vez.
    """
    resultado = []
    for nombre in nombres:
        nombre = normalizar_nombre(nombre)
        existente = _por_nombre(db, negocio_id, nombre)
        if existente and existente.activo:
            resultado.append(existente)
        else:
            resultado.append(agregar(db, negocio_id, nombre))
    return resultado


def renombrar(db: Session, negocio_id: int, servicio_id: int, nombre: str) -> Servicio:
    """Cambia el nombre. El historial muestra el nombre nuevo (es el mismo servicio)."""
    servicio = _del_negocio(db, negocio_id, servicio_id)
    nombre = normalizar_nombre(nombre)
    otro = _por_nombre(db, negocio_id, nombre)
    if otro and otro.id != servicio.id:
        estado = "" if otro.activo else " (desactivado)"
        raise ErrorServicios(f"Ya existe el servicio «{otro.nombre}»{estado}.")
    servicio.nombre = nombre
    _guardar(db, nombre)
    return servicio


def mover(db: Session, negocio_id: int, servicio_id: int, direccion: str) -> None:
    """Intercambia el servicio con su vecino de arriba o de abajo en la lista del cajero."""
    if direccion not in ("arriba", "abajo"):
        raise ErrorServicios("Dirección inválida.")
    servicio = _del_negocio(db, negocio_id, servicio_id)
    lista = activos(db, negocio_id)
    if servicio not in lista:
        raise ErrorServicios("Solo se pueden ordenar los servicios activos.")
    i = lista.index(servicio)
    j = i - 1 if direccion == "arriba" else i + 1
    if not 0 <= j < len(lista):
        return  # ya está en el borde: no hay nada que mover
    # Se renumera toda la lista: así el orden queda limpio aunque hubiera empates.
    lista[i], lista[j] = lista[j], lista[i]
    for posicion, s in enumerate(lista):
        s.orden = posicion
    db.commit()


def cambiar_activo(db: Session, negocio_id: int, servicio_id: int, activo: bool) -> Servicio:
    servicio = _del_negocio(db, negocio_id, servicio_id)
    if servicio.activo == activo:
        return servicio
    if activo:
        _revisar_cupo(db, negocio_id)
        servicio.orden = _siguiente_orden(db, negocio_id)  # vuelve al final de la lista
    servicio.activo = activo
    db.commit()
    return servicio


def _guardar(db: Session, nombre: str) -> None:
    # La revisión de nombre repetido se hace antes; esto cubre dos personas agregando el mismo
    # servicio al mismo tiempo (lo frena el UNIQUE de la BD).
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ErrorServicios(f"Ya existe el servicio «{nombre}».") from None


def _del_negocio(db: Session, negocio_id: int, servicio_id: int) -> Servicio:
    # Un id de otro negocio da el mismo error que uno inexistente. El rango evita que un id
    # enorme escrito en la URL desborde el INTEGER de Postgres.
    servicio = db.get(Servicio, servicio_id) if 0 < servicio_id < 2**31 else None
    if servicio is None or servicio.negocio_id != negocio_id:
        raise ErrorServicios("Ese servicio no existe.")
    return servicio


def _por_nombre(db: Session, negocio_id: int, nombre: str) -> Servicio | None:
    return db.scalar(
        select(Servicio).where(
            Servicio.negocio_id == negocio_id, func.lower(Servicio.nombre) == nombre.lower()
        )
    )


def _siguiente_orden(db: Session, negocio_id: int) -> int:
    ultimo = db.scalar(
        select(func.max(Servicio.orden)).where(Servicio.negocio_id == negocio_id, Servicio.activo)
    )
    return 0 if ultimo is None else ultimo + 1


def _revisar_cupo(db: Session, negocio_id: int) -> None:
    cuantos = db.scalar(
        select(func.count()).where(Servicio.negocio_id == negocio_id, Servicio.activo)
    )
    if cuantos >= MAXIMO_ACTIVOS:
        raise ErrorServicios(
            f"Hay {MAXIMO_ACTIVOS} servicios activos, el máximo. Desactiva alguno primero."
        )
