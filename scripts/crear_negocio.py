"""Crea (o actualiza) un negocio.

Uso:
    uv run python -m scripts.crear_negocio --slug barberia-juan --nombre "Barbería Juan" \\
        --sellos 10 --premio "Corte gratis" --color-fondo "#1F2937" [--logo ruta/logo.png]

Con --actualizar modifica un negocio existente (solo los campos que se indiquen).

Permisos distintos a los por defecto (ver app/permisos.py), repitiendo --permiso:
    uv run python -m scripts.crear_negocio --slug barberia-juan --actualizar \\
        --permiso forzar_sello=administrador --permiso canjear=administrador
Poner un permiso en su rol por defecto quita el ajuste.

Servicios que el cajero elige al sumar un sello, repitiendo --servicio (en ese orden):
    uv run python -m scripts.crear_negocio --slug barberia-juan --actualizar \
        --servicio "Corte" --servicio "Corte + barba" --servicio "Barba"
Repetir el comando no duplica servicios. Para ordenar, renombrar o desactivar: /dueno/servicios.
"""

import argparse
import re
import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Negocio
from app.permisos import NOMBRE_ROL, validar_ajustes
from app.services import servicios as servicios_srv
from app.services.servicios import ErrorServicios

RAIZ = Path(__file__).resolve().parents[1]
REGEX_SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
REGEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
CAMPOS = (
    "nombre",
    "sellos_para_premio",
    "descripcion_premio",
    "color_fondo",
    "color_texto",
    "color_etiqueta",
    "minutos_entre_sellos",
)
POR_DEFECTO = {"color_texto": "#FFFFFF", "color_etiqueta": "#D1D5DB", "minutos_entre_sellos": 60}


def crear_negocio(
    db: Session,
    slug: str,
    actualizar: bool = False,
    permisos: Mapping[str, str] | None = None,
    servicios: Sequence[str] | None = None,
    **campos,
) -> Negocio:
    """Crea el negocio o, con actualizar=True, modifica los campos dados (los None se ignoran).

    `permisos` ({permiso: rol mínimo}) se suma a los ajustes que el negocio ya tenga.
    `servicios` se agregan al final de la lista del negocio (los que ya existen no se duplican).
    """
    campos = {k: v for k, v in campos.items() if v is not None}
    desconocidos = set(campos) - set(CAMPOS)
    if desconocidos:
        raise ValueError(f"Campos desconocidos: {', '.join(sorted(desconocidos))}")
    _validar(slug, campos)
    if permisos:
        validar_ajustes(permisos)  # antes de tocar la BD: un error no deja nada a medias
    try:
        for nombre in servicios or ():
            servicios_srv.normalizar_nombre(nombre)
    except ErrorServicios as e:
        raise ValueError(f"Servicio inválido «{nombre}»: {e}") from None

    negocio = db.scalar(select(Negocio).where(Negocio.slug == slug))
    if negocio and not actualizar:
        raise ValueError(f"Ya existe un negocio con slug '{slug}' (usa --actualizar).")
    if not negocio and actualizar:
        raise ValueError(f"No existe un negocio con slug '{slug}'.")

    if negocio is None:
        faltan = {"nombre", "sellos_para_premio", "descripcion_premio", "color_fondo"} - set(campos)
        if faltan:
            raise ValueError(f"Faltan datos obligatorios: {', '.join(sorted(faltan))}")
        negocio = Negocio(slug=slug, **(POR_DEFECTO | campos))
        db.add(negocio)
    else:
        for campo, valor in campos.items():
            setattr(negocio, campo, valor)
    if permisos:
        # Se asigna un dict nuevo (no se modifica el existente) para que SQLAlchemy note el cambio.
        negocio.permisos = validar_ajustes({**(negocio.permisos or {}), **permisos}) or None
    db.commit()
    if servicios:
        try:
            servicios_srv.asegurar(db, negocio.id, servicios)
        except ErrorServicios as e:  # ej. el tope de servicios activos
            raise ValueError(str(e)) from None
    return negocio


def parsear_permisos(valores: list[str]) -> dict[str, str]:
    """['forzar_sello=administrador'] → {'forzar_sello': 'administrador'}."""
    permisos = {}
    for valor in valores:
        permiso, signo, rol = valor.partition("=")
        if not signo or not permiso.strip() or not rol.strip():
            raise ValueError(f"Formato de --permiso inválido: '{valor}' (usa permiso=rol).")
        permisos[permiso.strip()] = rol.strip()
    return permisos


def copiar_logo(slug: str, origen: Path) -> Path:
    """Copia el logo (PNG) a assets/negocios/{slug}/logo.png."""
    if origen.suffix.lower() != ".png" or not origen.is_file():
        raise ValueError(f"El logo debe ser un archivo .png existente: {origen}")
    destino = RAIZ / "assets" / "negocios" / slug / "logo.png"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origen, destino)
    return destino


def _validar(slug: str, campos: dict) -> None:
    if not REGEX_SLUG.match(slug):
        raise ValueError("El slug solo admite minúsculas, números y guiones (ej. barberia-juan).")
    for campo in ("color_fondo", "color_texto", "color_etiqueta"):
        if campo in campos and not REGEX_COLOR.match(campos[campo]):
            raise ValueError(f"{campo} debe tener formato #RRGGBB.")
    if campos.get("sellos_para_premio", 1) < 1:
        raise ValueError("Los sellos para el premio deben ser al menos 1.")
    if campos.get("minutos_entre_sellos", 0) < 0:
        raise ValueError("Los minutos entre sellos no pueden ser negativos.")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Crea o actualiza un negocio.")
    p.add_argument("--slug", required=True, help="identificador para URLs, ej. barberia-juan")
    p.add_argument("--nombre")
    p.add_argument("--sellos", type=int, dest="sellos_para_premio")
    p.add_argument("--premio", dest="descripcion_premio")
    p.add_argument("--color-fondo", dest="color_fondo")
    p.add_argument("--color-texto", dest="color_texto")
    p.add_argument("--color-etiqueta", dest="color_etiqueta")
    p.add_argument("--minutos-entre-sellos", type=int, dest="minutos_entre_sellos")
    p.add_argument("--logo", type=Path, help="PNG del logo; se copia a assets/negocios/{slug}/")
    p.add_argument(
        "--permiso",
        action="append",
        default=[],
        metavar="PERMISO=ROL",
        help="cambia el rol mínimo de un permiso (se puede repetir)",
    )
    p.add_argument(
        "--servicio",
        action="append",
        default=[],
        dest="servicios",
        metavar="NOMBRE",
        help="servicio que el cajero elige al sellar (se puede repetir; en ese orden)",
    )
    p.add_argument("--actualizar", action="store_true", help="modifica un negocio existente")
    args = vars(p.parse_args(argv))
    slug, logo, actualizar = args.pop("slug"), args.pop("logo"), args.pop("actualizar")

    try:
        permisos = parsear_permisos(args.pop("permiso"))
        # El logo se valida y copia antes, para no dejar un negocio creado a medias.
        destino_logo = copiar_logo(slug, logo) if logo else None
        with SessionLocal() as db:
            negocio = crear_negocio(
                db,
                slug,
                actualizar=actualizar,
                permisos=permisos,
                servicios=args.pop("servicios"),
                **args,
            )
            lista = [s.nombre for s in servicios_srv.activos(db, negocio.id)]
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    accion = "actualizado" if actualizar else "creado"
    print(f"Negocio {accion}: {negocio.nombre} (slug={negocio.slug}, id={negocio.id})")
    print(f"  Premio: {negocio.descripcion_premio} con {negocio.sellos_para_premio} sellos")
    if destino_logo:
        print(f"  Logo: {destino_logo.relative_to(RAIZ)}")
    if negocio.permisos:
        ajustes = ", ".join(
            f"{k} desde {NOMBRE_ROL[v]}" for k, v in sorted(negocio.permisos.items())
        )
        print(f"  Permisos distintos a los por defecto: {ajustes}")
    if lista:
        print(f"  Servicios: {', '.join(lista)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
