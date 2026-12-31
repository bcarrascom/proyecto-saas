import secrets
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.permisos import ROLES

TIPOS_TRANSACCION = ("sello", "canje", "ajuste")
REGEX_COLOR = "^#[0-9A-Fa-f]{6}$"


def _serial() -> str:
    return str(uuid.uuid4())


def _auth_token() -> str:
    return secrets.token_urlsafe(32)


class ConTiempos:
    """id + creado_en + actualizado_en (UTC, timezone-aware) para todas las tablas."""

    id: Mapped[int] = mapped_column(primary_key=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Negocio(ConTiempos, Base):
    __tablename__ = "negocios"
    __table_args__ = (
        CheckConstraint("sellos_para_premio > 0", name="sellos_para_premio_positivo"),
        CheckConstraint("minutos_entre_sellos >= 0", name="minutos_entre_sellos_no_negativo"),
        CheckConstraint(f"color_fondo ~ '{REGEX_COLOR}'", name="color_fondo_hex"),
        CheckConstraint(f"color_texto ~ '{REGEX_COLOR}'", name="color_texto_hex"),
        CheckConstraint(f"color_etiqueta ~ '{REGEX_COLOR}'", name="color_etiqueta_hex"),
    )

    slug: Mapped[str] = mapped_column(String(60), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    sellos_para_premio: Mapped[int] = mapped_column(Integer)
    descripcion_premio: Mapped[str] = mapped_column(Text)
    color_fondo: Mapped[str] = mapped_column(String(7))
    color_texto: Mapped[str] = mapped_column(String(7))
    color_etiqueta: Mapped[str] = mapped_column(String(7))
    minutos_entre_sellos: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    google_class_id: Mapped[str | None] = mapped_column(Text)
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Ajustes de permisos del negocio, {permiso: rol mínimo}. NULL = los valores por defecto
    # (ver app/permisos.py). Se validan al guardarlos (scripts/crear_negocio.py).
    permisos: Mapped[dict[str, str] | None] = mapped_column(JSONB)


class UsuarioNegocio(ConTiempos, Base):
    __tablename__ = "usuarios_negocio"
    __table_args__ = (CheckConstraint(f"rol IN {ROLES}", name="rol_valido"),)

    negocio_id: Mapped[int] = mapped_column(ForeignKey("negocios.id"), index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    hash_password: Mapped[str] = mapped_column(Text)
    nombre: Mapped[str] = mapped_column(String(120))
    rol: Mapped[str] = mapped_column(String(20))
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")

    negocio: Mapped[Negocio] = relationship()


class Servicio(ConTiempos, Base):
    """Tipo de servicio que el cajero elige al sumar un sello (lista plana, sin precios).

    No se borran: se desactivan, así el historial sigue mostrando su nombre.
    """

    __tablename__ = "servicios"
    __table_args__ = (UniqueConstraint("negocio_id", "nombre"),)

    negocio_id: Mapped[int] = mapped_column(ForeignKey("negocios.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(40))
    # Posición en la lista del cajero (menor = primero).
    orden: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class Cliente(ConTiempos, Base):
    __tablename__ = "clientes"
    __table_args__ = (
        CheckConstraint("telefono IS NOT NULL OR email IS NOT NULL", name="telefono_o_email"),
        # Día y mes van juntos; el año es opcional pero solo si hay día y mes.
        CheckConstraint(
            "(cumple_dia IS NULL AND cumple_mes IS NULL AND cumple_anio IS NULL)"
            " OR (cumple_dia BETWEEN 1 AND 31 AND cumple_mes BETWEEN 1 AND 12"
            " AND (cumple_anio IS NULL OR cumple_anio BETWEEN 1900 AND 2100))",
            name="cumple_valido",
        ),
        CheckConstraint("sellos_actuales >= 0", name="sellos_actuales_no_negativo"),
        CheckConstraint("premios_canjeados >= 0", name="premios_canjeados_no_negativo"),
        UniqueConstraint("negocio_id", "telefono"),
        UniqueConstraint("negocio_id", "email"),
    )

    negocio_id: Mapped[int] = mapped_column(ForeignKey("negocios.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    telefono: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(String(254))
    cumple_dia: Mapped[int | None] = mapped_column(SmallInteger)
    cumple_mes: Mapped[int | None] = mapped_column(SmallInteger)
    cumple_anio: Mapped[int | None] = mapped_column(SmallInteger)
    serial: Mapped[str] = mapped_column(String(36), unique=True, default=_serial)
    auth_token: Mapped[str] = mapped_column(Text, default=_auth_token)
    sellos_actuales: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    premios_canjeados: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    consentimiento_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    pase_actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    negocio: Mapped[Negocio] = relationship()


class Transaccion(ConTiempos, Base):
    __tablename__ = "transacciones"
    __table_args__ = (
        CheckConstraint(f"tipo IN {TIPOS_TRANSACCION}", name="tipo_valido"),
        CheckConstraint("cantidad <> 0", name="cantidad_no_cero"),
        # Cooldown (último sello del cliente) y métricas por fecha.
        Index("ix_transacciones_cliente_creado", "cliente_id", "creado_en"),
    )

    # Borrar un cliente (derecho a eliminación) borra su historial.
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id", ondelete="CASCADE"))
    # Nullable: si se borra un usuario del panel, el historial se conserva.
    usuario_negocio_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios_negocio.id", ondelete="SET NULL")
    )
    # Servicio elegido al sumar el sello. NULL en canjes, en "Otro servicio" y en las visitas
    # anteriores a la lista de servicios.
    servicio_id: Mapped[int | None] = mapped_column(ForeignKey("servicios.id"))
    tipo: Mapped[str] = mapped_column(String(10))
    # Con signo: un 'ajuste' negativo corrige un sello puesto por error.
    cantidad: Mapped[int] = mapped_column(Integer)
    nota: Mapped[str | None] = mapped_column(Text)

    cliente: Mapped[Cliente] = relationship()
    servicio: Mapped[Servicio | None] = relationship()
    usuario: Mapped[UsuarioNegocio | None] = relationship()


class AppleRegistro(ConTiempos, Base):
    __tablename__ = "apple_registros"
    __table_args__ = (UniqueConstraint("device_library_identifier", "cliente_id"),)

    device_library_identifier: Mapped[str] = mapped_column(Text)
    push_token: Mapped[str] = mapped_column(Text)
    cliente_id: Mapped[int] = mapped_column(
        ForeignKey("clientes.id", ondelete="CASCADE"), index=True
    )


class AppleLog(ConTiempos, Base):
    __tablename__ = "apple_logs"

    mensaje: Mapped[str] = mapped_column(Text)
