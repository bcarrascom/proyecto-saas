"""Crea "Barbería Demo" con clientes y ~3 meses de historial realista, para pitch y desarrollo.

Uso:
    uv run python -m scripts.seed_demo [--reset] [--password CLAVE] [--semilla 42]

Solo toca el negocio demo (slug barberia-demo). Con --reset lo borra y lo vuelve a crear.
Las visitas pasan por services/sellos.py, así que respetan las mismas reglas que el panel.
"""

import argparse
import random
import secrets
import sys
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Cliente, Negocio, Servicio, Transaccion, UsuarioNegocio
from app.services import sellos, servicios
from scripts.crear_negocio import crear_negocio
from scripts.crear_usuario_negocio import crear_usuario_negocio

SLUG = "barberia-demo"
DIAS_DE_HISTORIA = 90
# Hora de Chile (verano). Basta para repartir visitas en horario de atención.
HORA_CHILE = timezone(timedelta(hours=-3))
HORA_APERTURA, HORA_CIERRE = 10, 20

NOMBRES = (
    "Matías Benjamín Vicente Martín Agustín Joaquín Tomás Sebastián Cristóbal Diego Felipe "
    "Nicolás Ignacio Lucas Maximiliano Gabriel Francisco José Pedro Álvaro Rodrigo Javier "
    "Camila Valentina Javiera Fernanda Catalina Constanza Antonia Sofía Francisca Isidora"
).split()
APELLIDOS = (
    "González Muñoz Rojas Díaz Pérez Soto Contreras Silva Martínez Sepúlveda Morales "
    "Rodríguez López Fuentes Hernández Torres Araya Flores Espinoza Valenzuela Castillo "
    "Tapia Reyes Gutiérrez Castro Pizarro Álvarez Vásquez Sánchez Fernández"
).split()


# Servicios de la demo y qué tan seguido se piden. None = "Otro servicio" (sin clasificar).
SERVICIOS = ("Corte", "Corte + barba", "Barba", "Perfilado")
PESOS_SERVICIO = {"Corte": 50, "Corte + barba": 25, "Barba": 12, "Perfilado": 8, None: 5}


@dataclass(frozen=True)
class Perfil:
    nombre: str
    peso: int
    dias_entre_visitas: tuple[int, int] | None  # None = una sola visita
    max_dias_desde_inicio: int  # cuándo puede inscribirse, contado desde el inicio del período


PERFILES = (
    Perfil("semanal", 10, (6, 9), 25),
    Perfil("frecuente", 25, (12, 21), 60),
    Perfil("ocasional", 40, (25, 50), 75),
    Perfil("unica", 25, None, DIAS_DE_HISTORIA),
)


@dataclass
class Resumen:
    clientes: int
    sellos: int
    ajustes: int
    canjes: int
    cumpleanos_mes: int
    password: str


def sembrar(
    db: Session,
    *,
    ahora: datetime | None = None,
    semilla: int = 42,
    n_clientes: int = 80,
    password: str | None = None,
) -> Resumen:
    ahora = ahora or datetime.now(UTC)
    rng = random.Random(semilla)
    # Generador aparte para los servicios: agregarlos no cambia el resto del historial, que con
    # la misma semilla sigue siendo idéntico al de antes.
    rng_servicios = random.Random(f"{semilla}-servicios")
    password = password or secrets.token_urlsafe(9)
    inicio = ahora - timedelta(days=DIAS_DE_HISTORIA)

    negocio = crear_negocio(
        db,
        SLUG,
        nombre="Barbería Demo",
        sellos_para_premio=10,
        descripcion_premio="Corte de pelo gratis",
        color_fondo="#1F2937",
        color_texto="#FFFFFF",
        color_etiqueta="#F59E0B",
        servicios=SERVICIOS,
    )
    negocio.creado_en = inicio - timedelta(days=1)
    por_nombre = {s.nombre: s.id for s in servicios.activos(db, negocio.id)}
    opciones = list(PESOS_SERVICIO)

    def servicio_al_azar() -> int | None:
        nombre = rng_servicios.choices(opciones, weights=list(PESOS_SERVICIO.values()))[0]
        return por_nombre[nombre] if nombre else None

    dueno = crear_usuario_negocio(
        db, SLUG, "dueno@barberia-demo.cl", "Don Carlos", "dueno", password
    )
    encargado = crear_usuario_negocio(
        db, SLUG, "encargado@barberia-demo.cl", "Marcela", "administrador", password
    )
    barbero = crear_usuario_negocio(
        db, SLUG, "barbero@barberia-demo.cl", "Kevin", "empleado", password
    )

    # Cumpleaños este mes para algunos clientes, para que la lista del panel no salga vacía.
    con_cumple_este_mes = set(rng.sample(range(n_clientes), k=min(7, n_clientes)))
    telefonos: set[str] = set()

    for i in range(n_clientes):
        perfil = rng.choices(PERFILES, weights=[p.peso for p in PERFILES])[0]
        visitas = _fechas_de_visita(rng, perfil, inicio, ahora)
        if not visitas:
            continue

        cliente = _nuevo_cliente(rng, negocio, i in con_cumple_este_mes, ahora, telefonos)
        cliente.creado_en = cliente.consentimiento_en = visitas[0] - timedelta(minutes=5)
        db.add(cliente)
        db.commit()

        for momento in visitas:
            # Un solo número al azar (no dos): la misma semilla sigue dando el mismo historial.
            azar = rng.random()
            usuario = barbero if azar < 0.8 else encargado if azar < 0.9 else dueno
            if sellos.premio_disponible(cliente):
                sellos.canjear(db, cliente.id, usuario, ahora=momento)
                continue
            sellos.sumar_sello(
                db, cliente.id, usuario, servicio_id=servicio_al_azar(), ahora=momento
            )
            # De vez en cuando vuelve el mismo día y el barbero fuerza el sello.
            if perfil.dias_entre_visitas and rng.random() < 0.05:
                segunda = momento + timedelta(minutes=rng.randint(30, 120))
                antes_del_cierre = segunda.astimezone(HORA_CHILE).hour < HORA_CIERRE
                if antes_del_cierre and segunda <= ahora and not sellos.premio_disponible(cliente):
                    sellos.sumar_sello(
                        db,
                        cliente.id,
                        usuario,
                        forzar=True,
                        servicio_id=servicio_al_azar(),
                        nota="Volvió el mismo día",
                        ahora=segunda,
                    )

    return _resumen(db, negocio, ahora, password)


def borrar_demo(db: Session) -> bool:
    """Borra el negocio demo y todo lo suyo. No toca ningún otro negocio."""
    negocio = db.scalar(select(Negocio).where(Negocio.slug == SLUG))
    if negocio is None:
        return False
    # Transacciones y registros Apple caen por ON DELETE CASCADE al borrar clientes.
    db.execute(delete(Cliente).where(Cliente.negocio_id == negocio.id))
    db.execute(delete(UsuarioNegocio).where(UsuarioNegocio.negocio_id == negocio.id))
    db.execute(delete(Servicio).where(Servicio.negocio_id == negocio.id))
    db.delete(negocio)
    db.commit()
    return True


def _fechas_de_visita(rng, perfil: Perfil, inicio: datetime, ahora: datetime) -> list[datetime]:
    dia = (inicio + timedelta(days=rng.uniform(0, perfil.max_dias_desde_inicio))).date()
    visitas = []
    while True:
        momento = _en_horario(rng, _ajustar_dia(rng, dia))
        if momento > ahora:
            break
        visitas.append(momento)
        if perfil.dias_entre_visitas is None:
            break
        dia = momento.astimezone(HORA_CHILE).date() + timedelta(
            days=rng.randint(*perfil.dias_entre_visitas)
        )
    return visitas


def _ajustar_dia(rng, dia: date) -> date:
    """Domingo cerrado; parte de las visitas se corre al viernes o sábado más cercano."""
    if dia.weekday() < 4 and rng.random() < 0.3:
        dia += timedelta(days=4 - dia.weekday() + rng.randint(0, 1))
    if dia.weekday() == 6:
        dia += timedelta(days=1)
    return dia


def _en_horario(rng, dia: date) -> datetime:
    local = datetime.combine(
        dia, time(rng.randint(HORA_APERTURA, HORA_CIERRE - 1), rng.randint(0, 59)), HORA_CHILE
    )
    return local.astimezone(UTC)


def _nuevo_cliente(
    rng, negocio: Negocio, cumple_este_mes: bool, ahora: datetime, telefonos: set[str]
) -> Cliente:
    nombre, apellido = rng.choice(NOMBRES), rng.choice(APELLIDOS)
    telefono = email = None
    contacto = rng.random()
    if contacto < 0.9:
        telefono = _telefono_unico(rng, telefonos)
    if contacto >= 0.8:
        email = f"{_ascii(nombre)}.{_ascii(apellido)}{rng.randint(1, 999)}@gmail.com"

    cumple_dia = cumple_mes = cumple_anio = None
    if cumple_este_mes or rng.random() < 0.6:
        cumple_mes = ahora.month if cumple_este_mes else rng.randint(1, 12)
        cumple_dia = rng.randint(1, 28)  # evita fechas inválidas (30 de febrero, etc.)
        if rng.random() < 0.5:
            cumple_anio = rng.randint(1965, 2006)

    return Cliente(
        negocio_id=negocio.id,
        nombre=f"{nombre} {apellido}",
        telefono=telefono,
        email=email,
        cumple_dia=cumple_dia,
        cumple_mes=cumple_mes,
        cumple_anio=cumple_anio,
    )


def _telefono_unico(rng, usados: set[str]) -> str:
    while True:
        telefono = f"+569{rng.randint(10_000_000, 99_999_999)}"
        if telefono not in usados:
            usados.add(telefono)
            return telefono


def _ascii(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def _resumen(db: Session, negocio: Negocio, ahora: datetime, password: str) -> Resumen:
    def contar(*condiciones) -> int:
        return db.scalar(
            select(func.count())
            .select_from(Transaccion)
            .join(Cliente)
            .where(Cliente.negocio_id == negocio.id, *condiciones)
        )

    return Resumen(
        clientes=db.scalar(select(func.count()).where(Cliente.negocio_id == negocio.id)),
        sellos=contar(Transaccion.tipo == "sello"),
        ajustes=contar(Transaccion.tipo == "ajuste", Transaccion.cantidad > 0),
        canjes=contar(Transaccion.tipo == "canje"),
        cumpleanos_mes=db.scalar(
            select(func.count()).where(
                Cliente.negocio_id == negocio.id, Cliente.cumple_mes == ahora.month
            )
        ),
        password=password,
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Crea el negocio demo con datos realistas.")
    p.add_argument("--reset", action="store_true", help="borra el negocio demo si ya existe")
    p.add_argument("--password", help="clave de los usuarios demo (por defecto, una aleatoria)")
    p.add_argument("--semilla", type=int, default=42)
    args = p.parse_args(argv)

    with SessionLocal() as db:
        existe = db.scalar(select(Negocio.id).where(Negocio.slug == SLUG))
        if existe and not args.reset:
            print(f"Error: '{SLUG}' ya existe. Usa --reset para recrearlo.", file=sys.stderr)
            return 1
        if existe:
            borrar_demo(db)
            print(f"Negocio '{SLUG}' borrado.")
        try:
            r = sembrar(db, semilla=args.semilla, password=args.password)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    print(
        f"Barbería Demo lista: {r.clientes} clientes, {r.sellos} sellos, "
        f"{r.ajustes} forzados, {r.canjes} canjes, {r.cumpleanos_mes} cumpleaños este mes."
    )
    print(f"Servicios: {', '.join(SERVICIOS)}")
    print("Usuarios del panel (misma clave para los tres):")
    print("  dueno@barberia-demo.cl     (dueño)")
    print("  encargado@barberia-demo.cl (administrador)")
    print("  barbero@barberia-demo.cl   (empleado)")
    print(f"  clave: {r.password}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
