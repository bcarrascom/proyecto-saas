"""servicios por sello

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-26

- servicios: lista plana de tipos de servicio por negocio (sin precios). No se borran, se
  desactivan.
- transacciones.servicio_id: servicio elegido al sumar el sello (NULL en canjes, en "Otro
  servicio" y en todo el historial anterior).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "servicios",
        sa.Column("negocio_id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=40), nullable=False),
        sa.Column("orden", sa.Integer(), server_default="0", nullable=False),
        sa.Column("activo", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["negocio_id"], ["negocios.id"], name=op.f("fk_servicios_negocio_id_negocios")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_servicios")),
        sa.UniqueConstraint("negocio_id", "nombre", name=op.f("uq_servicios_negocio_id_nombre")),
    )
    op.create_index(op.f("ix_servicios_negocio_id"), "servicios", ["negocio_id"])
    op.add_column("transacciones", sa.Column("servicio_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_transacciones_servicio_id_servicios"),
        "transacciones",
        "servicios",
        ["servicio_id"],
        ["id"],
    )


def downgrade() -> None:
    # Se pierde qué servicio tuvo cada visita; las visitas en sí (y los sellos) quedan intactos.
    op.drop_constraint(
        op.f("fk_transacciones_servicio_id_servicios"), "transacciones", type_="foreignkey"
    )
    op.drop_column("transacciones", "servicio_id")
    op.drop_index(op.f("ix_servicios_negocio_id"), table_name="servicios")
    op.drop_table("servicios")
