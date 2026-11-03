"""Registro de clientes finales: normalización de contacto y deduplicación por negocio."""

import re
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Cliente, Negocio

REGEX_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalizar_telefono(valor: str) -> str:
    """Celular chileno a formato +569XXXXXXXX. Acepta '9 1234 5678', '+56 9 1234-5678', etc."""
    digitos = re.sub(r"[\s\-().]", "", valor).removeprefix("+")
    if digitos.startswith("56") and len(digitos) == 11:
        digitos = digitos[2:]
    if not (digitos.isdigit() and len(digitos) == 9 and digitos.startswith("9")):
        raise ValueError("Ingresa un celular chileno de 9 dígitos, ej. 9 1234 5678.")
    return f"+56{digitos}"


def normalizar_email(valor: str) -> str:
    email = valor.strip().lower()
    if len(email) > 254 or not REGEX_EMAIL.match(email):
        raise ValueError("Ingresa un correo válido.")
    return email


def validar_cumple(dia: int | None, mes: int | None, anio: int | None) -> None:
    """Día y mes van juntos; el año es opcional. Sin año se valida con uno bisiesto (29/02)."""
    if dia is None and mes is None:
        if anio is not None:
            raise ValueError("Si indicas el año de tu cumpleaños, indica también día y mes.")
        return
    if dia is None or mes is None:
        raise ValueError("Para el cumpleaños indica día y mes.")
    if anio is not None and not 1900 <= anio <= date.today().year:
        raise ValueError("El año de nacimiento no es válido.")
    try:
        date(anio or 2000, mes, dia)
    except ValueError:
        raise ValueError("Esa fecha de cumpleaños no existe.") from None


def buscar_existente(
    db: Session, negocio_id: int, telefono: str | None, email: str | None
) -> Cliente | None:
    """Cliente del negocio con el mismo teléfono (prioridad) o el mismo correo."""
    for columna, valor in ((Cliente.telefono, telefono), (Cliente.email, email)):
        if valor:
            cliente = db.scalar(
                select(Cliente).where(Cliente.negocio_id == negocio_id, columna == valor)
            )
            if cliente:
                return cliente
    return None


def registrar_cliente(
    db: Session,
    negocio: Negocio,
    *,
    nombre: str,
    telefono: str | None,
    email: str | None,
    cumple_dia: int | None = None,
    cumple_mes: int | None = None,
    cumple_anio: int | None = None,
    ahora: datetime | None = None,
) -> tuple[Cliente, bool]:
    """Crea el cliente o devuelve el existente. Retorna (cliente, es_nuevo).

    Los datos deben venir ya normalizados (ver schemas.RegistroCliente).
    """
    existente = buscar_existente(db, negocio.id, telefono, email)
    if existente:
        return existente, False

    ahora = ahora or datetime.now(UTC)
    cliente = Cliente(
        negocio_id=negocio.id,
        nombre=nombre,
        telefono=telefono,
        email=email,
        cumple_dia=cumple_dia,
        cumple_mes=cumple_mes,
        cumple_anio=cumple_anio,
        consentimiento_en=ahora,
        pase_actualizado_en=ahora,
    )
    db.add(cliente)
    try:
        db.commit()
    except IntegrityError:
        # Dos registros simultáneos con el mismo contacto: el UNIQUE de la BD decide.
        db.rollback()
        existente = buscar_existente(db, negocio.id, telefono, email)
        if existente is None:
            raise
        return existente, False
    return cliente, True
