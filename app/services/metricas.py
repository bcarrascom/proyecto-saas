"""Métricas del panel del dueño (sección 9b del plan).

Todo se filtra siempre por negocio_id. Los días se cuentan en hora de Chile: una visita a las
23:30 del lunes es del lunes, aunque en UTC ya sea martes.

Definiciones:
- visita: transacción 'sello', o 'ajuste' con cantidad > 0 (un sello forzado también es visita).
- forzada: solo 'ajuste' con cantidad > 0 (se muestra aparte, como control antifraude).
- recurrente: cliente con 2 o más visitas en total (todo el historial, no solo el período).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.config import ZONA_CHILE
from app.models import Cliente, Servicio, Transaccion
from app.services import servicios

# Con más días que esto (el período "todo" de un local con meses de uso) el gráfico agrupa por
# semana: 90 barras todavía se leen en un celular; 300 no.
MAX_BARRAS_DIARIAS = 92

# Una sola definición para todas las consultas (ver el docstring del módulo).
ES_VISITA = and_(Transaccion.tipo.in_(("sello", "ajuste")), Transaccion.cantidad > 0)
ES_FORZADA = and_(Transaccion.tipo == "ajuste", Transaccion.cantidad > 0)


@dataclass(frozen=True)
class Periodo:
    clave: str  # va en la URL: ?periodo=7d
    etiqueta: str  # botón del selector
    frase: str  # "12 visitas {frase}"
    dias: int | None  # None = desde el principio


PERIODOS = (
    Periodo("7d", "7 días", "en los últimos 7 días", 7),
    Periodo("30d", "30 días", "en los últimos 30 días", 30),
    Periodo("todo", "Todo", "desde el inicio", None),
)
PERIODO_POR_DEFECTO = "30d"


def periodo(clave: str | None) -> Periodo:
    """El período con esa clave; si no existe, el por defecto (la URL la escribe cualquiera)."""
    por_clave = {p.clave: p for p in PERIODOS}
    return por_clave.get(clave or "", por_clave[PERIODO_POR_DEFECTO])


@dataclass(frozen=True)
class Barra:
    inicio: date  # el día, o el lunes de la semana si se agrupa por semana
    visitas: int


@dataclass(frozen=True)
class Serie:
    agrupacion: str  # "dia" | "semana"
    barras: list[Barra]

    @property
    def maximo(self) -> int:
        return max((b.visitas for b in self.barras), default=0)


@dataclass(frozen=True)
class FilaServicio:
    nombre: str | None  # None = visitas sin servicio ("Otro servicio" o anteriores a la lista)
    visitas: int
    porcentaje: int  # sobre el total de visitas del período


@dataclass(frozen=True)
class Resumen:
    periodo: Periodo
    hoy: date  # en hora de Chile
    clientes_inscritos: int  # siempre el total, no depende del período
    clientes_nuevos: int
    visitas: int
    visitas_forzadas: int
    clientes_recurrentes: int  # siempre sobre el historial completo
    canjes: int
    serie: Serie
    cumpleanos: list[Cliente]  # cumplen este mes, ordenados por día
    # Visitas del período por servicio, de más a menos; "sin servicio" siempre al final.
    # None si el negocio no tiene lista de servicios (el panel no muestra el bloque).
    por_servicio: list[FilaServicio] | None = None

    @property
    def porcentaje_recurrentes(self) -> int:
        if not self.clientes_inscritos:
            return 0
        return round(100 * self.clientes_recurrentes / self.clientes_inscritos)


def inicio_del_periodo(p: Periodo, ahora: datetime) -> datetime | None:
    """Medianoche (hora de Chile) del primer día del período, en UTC. None = sin límite.

    "Últimos 7 días" = hoy y los 6 anteriores, completos: así el conteo y las 7 barras del
    gráfico cubren exactamente los mismos días.
    """
    if p.dias is None:
        return None
    hoy = ahora.astimezone(ZONA_CHILE).date()
    primer_dia = hoy - timedelta(days=p.dias - 1)
    return datetime.combine(primer_dia, time(0), tzinfo=ZONA_CHILE).astimezone(UTC)


def resumen(db: Session, negocio_id: int, p: Periodo, *, ahora: datetime | None = None) -> Resumen:
    ahora = ahora or datetime.now(UTC)
    hoy = ahora.astimezone(ZONA_CHILE).date()
    desde = inicio_del_periodo(p, ahora)

    del_negocio = Cliente.negocio_id == negocio_id
    en_periodo = [Transaccion.creado_en >= desde] if desde else []

    inscritos, nuevos = db.execute(
        select(
            func.count(),
            func.count().filter(Cliente.creado_en >= desde) if desde else func.count(),
        )
        .select_from(Cliente)
        .where(del_negocio)
    ).one()

    # Las tres cuentas de transacciones en una sola pasada (COUNT ... FILTER de Postgres).
    visitas, forzadas, canjes = db.execute(
        select(
            func.count().filter(ES_VISITA),
            func.count().filter(ES_FORZADA),
            func.count().filter(Transaccion.tipo == "canje"),
        )
        .select_from(Transaccion)
        .join(Cliente)
        .where(del_negocio, *en_periodo)
    ).one()

    con_dos_visitas = (
        select(Transaccion.cliente_id)
        .join(Cliente)
        .where(del_negocio, ES_VISITA)
        .group_by(Transaccion.cliente_id)
        .having(func.count() >= 2)
        .subquery()
    )
    recurrentes = db.scalar(select(func.count()).select_from(con_dos_visitas))

    return Resumen(
        periodo=p,
        hoy=hoy,
        clientes_inscritos=inscritos,
        clientes_nuevos=nuevos,
        visitas=visitas,
        visitas_forzadas=forzadas,
        clientes_recurrentes=recurrentes,
        canjes=canjes,
        serie=_serie(db, negocio_id, desde, hoy),
        cumpleanos=_cumpleanos_del_mes(db, negocio_id, hoy.month),
        por_servicio=_por_servicio(db, negocio_id, desde, visitas),
    )


def _por_servicio(
    db: Session, negocio_id: int, desde: datetime | None, total: int
) -> list[FilaServicio] | None:
    if not servicios.hay_servicios(db, negocio_id):
        return None
    filas = db.execute(
        select(Servicio.nombre, func.count())
        .select_from(Transaccion)
        .join(Cliente)
        .outerjoin(Servicio, Transaccion.servicio_id == Servicio.id)
        .where(
            Cliente.negocio_id == negocio_id,
            ES_VISITA,
            *([Transaccion.creado_en >= desde] if desde else []),
        )
        # Por id y no por nombre: un servicio renombrado sigue siendo uno solo.
        .group_by(Servicio.id, Servicio.nombre)
    ).all()
    # Orden: más visitas primero (a igual cantidad, por nombre); las sin servicio al final.
    filas = sorted(filas, key=lambda f: (f[0] is None, -f[1], (f[0] or "").lower()))
    return [FilaServicio(nombre, n, round(100 * n / total) if total else 0) for nombre, n in filas]


def _serie(db: Session, negocio_id: int, desde: datetime | None, hoy: date) -> Serie:
    """Visitas por día (o por semana si son muchos días), con los días sin visitas en 0."""
    # timezone('America/Santiago', creado_en) convierte a hora local en la BD; date() se queda
    # con el día. Postgres resuelve el cambio de hora con su propia base de zonas.
    dia_local = func.date(func.timezone(ZONA_CHILE.key, Transaccion.creado_en))
    filas = db.execute(
        select(dia_local, func.count())
        .select_from(Transaccion)
        .join(Cliente)
        .where(
            Cliente.negocio_id == negocio_id,
            ES_VISITA,
            *([Transaccion.creado_en >= desde] if desde else []),
        )
        .group_by(dia_local)
    ).all()
    por_dia: dict[date, int] = dict(filas)

    if desde:
        primer_dia = desde.astimezone(ZONA_CHILE).date()
    elif por_dia:
        primer_dia = min(por_dia)  # "todo": desde la primera visita
    else:
        return Serie("dia", [])

    if (hoy - primer_dia).days + 1 <= MAX_BARRAS_DIARIAS:
        dias = _rango(primer_dia, hoy, paso=1)
        return Serie("dia", [Barra(d, por_dia.get(d, 0)) for d in dias])

    por_semana: dict[date, int] = {}
    for d, n in por_dia.items():
        lunes = _lunes(d)
        por_semana[lunes] = por_semana.get(lunes, 0) + n
    semanas = _rango(_lunes(primer_dia), _lunes(hoy), paso=7)
    return Serie("semana", [Barra(s, por_semana.get(s, 0)) for s in semanas])


@dataclass(frozen=True)
class FilaCliente:
    cliente: Cliente
    ultima_visita: datetime | None
    visitas: int  # en todo el historial


def clientes_del_negocio(db: Session, negocio_id: int) -> list[FilaCliente]:
    """Todos los clientes del negocio con su última visita y total de visitas, en una consulta.

    Orden: los que vinieron más recientemente primero; los que nunca vinieron, al final.
    """
    ultima = func.max(Transaccion.creado_en).filter(ES_VISITA)
    visitas = func.count(Transaccion.id).filter(ES_VISITA)
    filas = db.execute(
        select(Cliente, ultima, visitas)
        # outerjoin: un cliente recién inscrito (sin transacciones) también aparece.
        .outerjoin(Transaccion, Transaccion.cliente_id == Cliente.id)
        .where(Cliente.negocio_id == negocio_id)
        .group_by(Cliente.id)
        .order_by(ultima.desc().nulls_last(), Cliente.nombre, Cliente.id)
    ).all()
    return [FilaCliente(c, u, v) for c, u, v in filas]


def _cumpleanos_del_mes(db: Session, negocio_id: int, mes: int) -> list[Cliente]:
    return list(
        db.scalars(
            select(Cliente)
            .where(Cliente.negocio_id == negocio_id, Cliente.cumple_mes == mes)
            .order_by(Cliente.cumple_dia, Cliente.nombre)
        )
    )


def _lunes(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _rango(desde: date, hasta: date, *, paso: int) -> list[date]:
    return [desde + timedelta(days=i) for i in range(0, (hasta - desde).days + 1, paso)]
