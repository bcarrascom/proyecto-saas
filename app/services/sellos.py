"""Reglas de negocio de sellos y canjes.

Toda modificación de sellos pasa por aquí: bloquea al cliente con SELECT ... FOR UPDATE,
registra la transacción, actualiza pase_actualizado_en, hace commit y recién después
notifica a las wallets.
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Cliente, Transaccion, UsuarioNegocio

log = logging.getLogger(__name__)


class ErrorSellos(Exception):
    """Base de los errores de reglas de negocio; el mensaje es apto para mostrar en el panel."""


class CooldownActivo(ErrorSellos):
    def __init__(self, minutos_restantes: int):
        self.minutos_restantes = minutos_restantes
        super().__init__(
            f"Este cliente recibió un sello hace poco. Faltan {minutos_restantes} min "
            "para el siguiente (se puede forzar)."
        )


class TarjetaLlena(ErrorSellos):
    def __init__(self):
        super().__init__("La tarjeta ya está completa: corresponde canjear el premio.")


class SellosInsuficientes(ErrorSellos):
    def __init__(self, actuales: int, requeridos: int):
        super().__init__(f"Faltan sellos para el premio ({actuales}/{requeridos}).")


class ClienteNoEncontrado(ErrorSellos):
    def __init__(self):
        super().__init__("Cliente no encontrado.")


def texto_sellos(cliente: Cliente) -> str:
    """Texto visible en el pase, ej. '6/10'."""
    return f"{cliente.sellos_actuales}/{cliente.negocio.sellos_para_premio}"


def premio_disponible(cliente: Cliente) -> bool:
    return cliente.sellos_actuales >= cliente.negocio.sellos_para_premio


def sumar_sello(
    db: Session,
    cliente_id: int,
    usuario: UsuarioNegocio | None,
    *,
    forzar: bool = False,
    nota: str | None = None,
    ahora: datetime | None = None,
) -> Transaccion:
    """Suma un sello. Si hay cooldown y forzar=True, se registra como 'ajuste'."""
    ahora = ahora or datetime.now(UTC)
    cliente = _bloquear_cliente(db, cliente_id, usuario)
    negocio = cliente.negocio

    if premio_disponible(cliente):
        db.rollback()
        raise TarjetaLlena()

    restantes = _minutos_de_cooldown(db, cliente, ahora)
    if restantes > 0 and not forzar:
        db.rollback()
        raise CooldownActivo(restantes)

    transaccion = Transaccion(
        cliente_id=cliente.id,
        usuario_negocio_id=usuario.id if usuario else None,
        tipo="ajuste" if restantes > 0 else "sello",
        cantidad=1,
        nota=nota,
        creado_en=ahora,
    )
    cliente.sellos_actuales += 1
    cliente.pase_actualizado_en = ahora
    db.add(transaccion)
    db.commit()

    log.info("sello cliente=%s negocio=%s tipo=%s", cliente.id, negocio.slug, transaccion.tipo)
    _notificar_cambio(cliente)
    return transaccion


def canjear(
    db: Session,
    cliente_id: int,
    usuario: UsuarioNegocio | None,
    *,
    nota: str | None = None,
    ahora: datetime | None = None,
) -> Transaccion:
    """Canjea el premio: resta sellos_para_premio e incrementa premios_canjeados."""
    ahora = ahora or datetime.now(UTC)
    cliente = _bloquear_cliente(db, cliente_id, usuario)
    requeridos = cliente.negocio.sellos_para_premio

    if cliente.sellos_actuales < requeridos:
        actuales = cliente.sellos_actuales
        db.rollback()
        raise SellosInsuficientes(actuales, requeridos)

    transaccion = Transaccion(
        cliente_id=cliente.id,
        usuario_negocio_id=usuario.id if usuario else None,
        tipo="canje",
        cantidad=-requeridos,
        nota=nota,
        creado_en=ahora,
    )
    cliente.sellos_actuales -= requeridos
    cliente.premios_canjeados += 1
    cliente.pase_actualizado_en = ahora
    db.add(transaccion)
    db.commit()

    log.info("canje cliente=%s negocio=%s", cliente.id, cliente.negocio.slug)
    _notificar_cambio(cliente)
    return transaccion


def _bloquear_cliente(db: Session, cliente_id: int, usuario: UsuarioNegocio | None) -> Cliente:
    # populate_existing: si el cliente ya estaba en la sesión, se recarga con los datos
    # leídos bajo el lock (si no, otro request concurrente podría pisar el valor).
    cliente = db.scalars(
        select(Cliente)
        .where(Cliente.id == cliente_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one_or_none()
    # Un usuario solo opera sobre clientes de su propio negocio.
    if cliente is None or (usuario is not None and usuario.negocio_id != cliente.negocio_id):
        db.rollback()
        raise ClienteNoEncontrado()
    return cliente


def ultima_visita(db: Session, cliente: Cliente) -> datetime | None:
    """Fecha del último sello (normal o forzado), o None si nunca recibió uno."""
    return db.scalar(
        select(func.max(Transaccion.creado_en)).where(
            Transaccion.cliente_id == cliente.id,
            Transaccion.tipo.in_(("sello", "ajuste")),
            Transaccion.cantidad > 0,
        )
    )


def minutos_de_cooldown(db: Session, cliente: Cliente, ahora: datetime | None = None) -> int:
    """Minutos que faltan para poder sumar otro sello sin forzar (0 si ya se puede).

    El panel lo usa para avisar antes de intentar; la regla real se aplica en sumar_sello.
    """
    return _minutos_de_cooldown(db, cliente, ahora or datetime.now(UTC))


def _minutos_de_cooldown(db: Session, cliente: Cliente, ahora: datetime) -> int:
    ultimo = ultima_visita(db, cliente)
    if ultimo is None:
        return 0
    falta = ultimo + timedelta(minutes=cliente.negocio.minutos_entre_sellos) - ahora
    if falta <= timedelta(0):
        return 0
    return max(1, int(falta.total_seconds() // 60))


def _notificar_cambio(cliente: Cliente) -> None:
    """Avisa a Google Wallet y Apple (APNs) del cambio. Se implementa en las Fases 4 y 5.

    Debe llamarse después del commit y nunca romper la respuesta: si falla, solo se registra.
    """
