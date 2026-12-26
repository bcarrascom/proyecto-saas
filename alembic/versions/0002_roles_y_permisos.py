"""roles con jerarquía y permisos por negocio

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-22

- usuarios_negocio.rol: ('dueno', 'staff') → ('empleado', 'administrador', 'dueno'); 'staff' pasa a
  'empleado'. La columna crece a 20 caracteres ('administrador' no cabía en 10).
- negocios.permisos: ajustes de permisos por negocio (JSONB, NULL = valores por defecto).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# op.f(): el nombre ya es el final (la naming convention no le agrega otro prefijo).
CHECK = "ck_usuarios_negocio_rol_valido"


def upgrade() -> None:
    op.drop_constraint(op.f(CHECK), "usuarios_negocio", type_="check")
    op.alter_column("usuarios_negocio", "rol", type_=sa.String(20), existing_type=sa.String(10))
    op.execute("UPDATE usuarios_negocio SET rol = 'empleado' WHERE rol = 'staff'")
    op.create_check_constraint(
        op.f(CHECK), "usuarios_negocio", "rol IN ('empleado', 'administrador', 'dueno')"
    )
    op.add_column("negocios", sa.Column("permisos", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("negocios", "permisos")
    op.drop_constraint(op.f(CHECK), "usuarios_negocio", type_="check")
    # Sin el rol intermedio, el administrador vuelve a 'staff' (pierde acceso a las métricas):
    # es la opción segura, nadie gana permisos al bajar de versión.
    op.execute(
        "UPDATE usuarios_negocio SET rol = 'staff' WHERE rol IN ('empleado', 'administrador')"
    )
    op.alter_column("usuarios_negocio", "rol", type_=sa.String(10), existing_type=sa.String(20))
    op.create_check_constraint(op.f(CHECK), "usuarios_negocio", "rol IN ('dueno', 'staff')")
