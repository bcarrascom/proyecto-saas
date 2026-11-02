"""Autenticación del panel. Por ahora solo el hash de contraseñas; el login llega en la Fase 2."""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()


def hashear(password: str) -> str:
    return _hasher.hash(password)


def verificar(hash_password: str, password: str) -> bool:
    try:
        return _hasher.verify(hash_password, password)
    except (VerificationError, InvalidHashError):
        return False
