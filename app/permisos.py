"""Roles y permisos del panel.

Los roles tienen jerarquía (empleado < administrador < dueño) y el código nunca pregunta por un
rol, sino por un permiso con nombre: `puede(usuario, "ver_metricas")`. Cada permiso tiene un rol
mínimo por defecto, y cada negocio puede cambiarlo en `negocios.permisos`
(ej. {"forzar_sello": "administrador"}).
"""

from collections.abc import Mapping
from typing import Protocol

# En orden de jerarquía: cada rol tiene todo lo que tienen los anteriores.
ROLES = ("empleado", "administrador", "dueno")
NIVEL = {rol: i for i, rol in enumerate(ROLES)}

NOMBRE_ROL = {"empleado": "Empleado", "administrador": "Administrador", "dueno": "Dueño"}

POR_DEFECTO = {
    "sumar_sello": "empleado",  # escanear, buscar y "+1 sello"
    "forzar_sello": "empleado",  # sumar aunque esté el cooldown (queda como 'ajuste')
    "canjear": "empleado",
    "ver_contacto_completo": "administrador",  # sin él, el teléfono y el correo salen ocultos
    "ver_metricas": "administrador",  # métricas y lista de clientes
    "ver_historial": "administrador",  # servicios de cada cliente (feature/servicios-por-sello)
    "editar_servicios": "administrador",  # lista de servicios (feature/servicios-por-sello)
    "gestionar_usuarios": "dueno",  # trabajadores y sus roles (feature/gestion-usuarios)
}

# No se pueden ajustar por negocio: si un administrador pudiera gestionar usuarios,
# podría darse a sí mismo (o a otro) cualquier rol.
FIJOS = frozenset({"gestionar_usuarios"})


class _ConRol(Protocol):
    rol: str
    negocio: "_ConPermisos"


class _ConPermisos(Protocol):
    permisos: Mapping[str, str] | None


def rol_minimo(negocio: _ConPermisos, permiso: str) -> str:
    """Rol mínimo para el permiso en este negocio (su ajuste o el valor por defecto)."""
    if permiso not in POR_DEFECTO:
        raise KeyError(f"Permiso desconocido: {permiso}")
    ajuste = (negocio.permisos or {}).get(permiso)
    # Un ajuste inválido (rol inexistente, o un permiso fijo) se ignora: vale el por defecto.
    # Los ajustes se validan al guardarlos; esto es solo una segunda línea de defensa.
    if permiso in FIJOS or ajuste not in NIVEL:
        return POR_DEFECTO[permiso]
    return ajuste


def puede(usuario: _ConRol, permiso: str) -> bool:
    nivel = NIVEL.get(usuario.rol)
    if nivel is None:
        return False
    return nivel >= NIVEL[rol_minimo(usuario.negocio, permiso)]


def validar_ajustes(ajustes: Mapping[str, str]) -> dict[str, str]:
    """Valida los ajustes de un negocio y quita los que coinciden con el valor por defecto."""
    limpios = {}
    for permiso, rol in ajustes.items():
        if permiso not in POR_DEFECTO:
            raise ValueError(
                f"Permiso desconocido: {permiso}. Existen: {', '.join(sorted(POR_DEFECTO))}."
            )
        if permiso in FIJOS:
            raise ValueError(f"El permiso {permiso} no se puede cambiar: es siempre del dueño.")
        if rol not in NIVEL:
            raise ValueError(f"Rol inválido para {permiso}: usa {', '.join(ROLES)}.")
        if rol != POR_DEFECTO[permiso]:
            limpios[permiso] = rol
    return limpios
