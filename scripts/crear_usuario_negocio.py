"""Crea un usuario del panel (dueño o staff) para un negocio.

Uso:
    uv run python -m scripts.crear_usuario_negocio --negocio barberia-juan \\
        --email juan@correo.cl --nombre "Juan" --rol dueno

Roles, de menos a más permisos: empleado, administrador, dueno (ver app/permisos.py).

La contraseña se pide por teclado (no como argumento, para que no quede en el historial).
"""

import argparse
import getpass
import re
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import hashear
from app.db import SessionLocal
from app.models import ROLES, Negocio, UsuarioNegocio

LARGO_MINIMO = 8
REGEX_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def crear_usuario_negocio(
    db: Session, negocio_slug: str, email: str, nombre: str, rol: str, password: str
) -> UsuarioNegocio:
    email = email.strip().lower()
    if not REGEX_EMAIL.match(email):
        raise ValueError("Correo inválido.")
    if rol not in ROLES:
        raise ValueError(f"Rol inválido: usa {', '.join(ROLES)}.")
    if len(password) < LARGO_MINIMO:
        raise ValueError(f"La contraseña debe tener al menos {LARGO_MINIMO} caracteres.")

    negocio = db.scalar(select(Negocio).where(Negocio.slug == negocio_slug))
    if negocio is None:
        raise ValueError(f"No existe un negocio con slug '{negocio_slug}'.")
    if db.scalar(select(UsuarioNegocio).where(UsuarioNegocio.email == email)):
        raise ValueError(f"Ya existe un usuario con el correo {email}.")

    usuario = UsuarioNegocio(
        negocio_id=negocio.id,
        email=email,
        nombre=nombre.strip(),
        rol=rol,
        hash_password=hashear(password),
    )
    db.add(usuario)
    db.commit()
    return usuario


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Crea un usuario del panel de un negocio.")
    p.add_argument("--negocio", required=True, help="slug del negocio")
    p.add_argument("--email", required=True)
    p.add_argument("--nombre", required=True)
    p.add_argument("--rol", required=True, choices=ROLES)
    args = p.parse_args(argv)

    password = getpass.getpass("Contraseña: ")
    if password != getpass.getpass("Repetir contraseña: "):
        print("Error: las contraseñas no coinciden.", file=sys.stderr)
        return 1

    try:
        with SessionLocal() as db:
            usuario = crear_usuario_negocio(
                db, args.negocio, args.email, args.nombre, args.rol, password
            )
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    print(f"Usuario creado: {usuario.email} ({usuario.rol}) en {args.negocio}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
