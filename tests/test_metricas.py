import itertools
from datetime import UTC, date, datetime, timedelta

import pytest

from app.config import ZONA_CHILE
from app.models import Cliente, Negocio, Transaccion
from app.services import metricas


def chile(*args) -> datetime:
    return datetime(*args, tzinfo=ZONA_CHILE)


AHORA = chile(2026, 11, 15, 15, 0)  # domingo
HACE_DOS_MESES = AHORA - timedelta(days=60)


@pytest.fixture
def otro_local(db) -> Negocio:
    n = Negocio(
        slug="otro-local",
        nombre="Otro Local",
        sellos_para_premio=5,
        descripcion_premio="Café gratis",
        color_fondo="#000000",
        color_texto="#FFFFFF",
        color_etiqueta="#FFFFFF",
    )
    db.add(n)
    db.commit()
    return n


@pytest.fixture
def nuevo_cliente(db, local):
    """nuevo_cliente(negocio=local, creado=..., cumple=(dia, mes)): inscribe un cliente."""
    numeros = itertools.count(1)

    def _crear(negocio=None, creado=HACE_DOS_MESES, nombre=None, cumple=None) -> Cliente:
        n = next(numeros)
        dia, mes = cumple or (None, None)
        cliente = Cliente(
            negocio_id=(negocio or local).id,
            nombre=nombre or f"Cliente {n}",
            telefono=f"+5691000{n:04d}",
            cumple_dia=dia,
            cumple_mes=mes,
            consentimiento_en=creado,
            creado_en=creado,
        )
        db.add(cliente)
        db.commit()
        return cliente

    return _crear


@pytest.fixture
def registrar(db):
    """registrar(cliente, cuando, tipo='sello', cantidad=1): agrega una transacción con su fecha."""

    def _registrar(cliente, cuando, tipo="sello", cantidad=1):
        db.add(Transaccion(cliente_id=cliente.id, tipo=tipo, cantidad=cantidad, creado_en=cuando))
        db.commit()

    return _registrar


def calcular(db, negocio, clave="30d", ahora=AHORA) -> metricas.Resumen:
    return metricas.resumen(db, negocio.id, metricas.periodo(clave), ahora=ahora)


def barras(resumen) -> dict[date, int]:
    return {b.inicio: b.visitas for b in resumen.serie.barras}


# --- períodos ---


@pytest.mark.parametrize("clave", [None, "", "90d", "TODO"])
def test_periodo_desconocido_usa_el_por_defecto(clave):
    assert metricas.periodo(clave).clave == "30d"


def test_inicio_del_periodo_es_medianoche_de_chile():
    assert metricas.inicio_del_periodo(metricas.periodo("7d"), AHORA) == chile(2026, 11, 9)
    assert metricas.inicio_del_periodo(metricas.periodo("30d"), AHORA) == chile(2026, 10, 17)
    assert metricas.inicio_del_periodo(metricas.periodo("todo"), AHORA) is None


def test_bordes_del_periodo(db, local, nuevo_cliente, registrar):
    c = nuevo_cliente()
    registrar(c, chile(2026, 11, 8, 23, 59))  # justo antes del primer día de "7 días"
    registrar(c, chile(2026, 11, 9, 0, 0))  # justo en el inicio
    assert calcular(db, local, "7d").visitas == 1
    assert calcular(db, local, "30d").visitas == 2


@pytest.mark.parametrize(("clave", "esperado"), [("7d", 0), ("30d", 1), ("todo", 1)])
def test_visita_de_hace_20_dias_segun_periodo(db, local, nuevo_cliente, registrar, clave, esperado):
    registrar(nuevo_cliente(), AHORA - timedelta(days=20))
    assert calcular(db, local, clave).visitas == esperado


# --- conteos ---


def test_negocio_sin_datos(db, local):
    r = calcular(db, local, "7d")
    assert (r.clientes_inscritos, r.clientes_nuevos, r.visitas, r.canjes) == (0, 0, 0, 0)
    assert (r.visitas_forzadas, r.clientes_recurrentes, r.porcentaje_recurrentes) == (0, 0, 0)
    assert r.cumpleanos == []
    assert [b.visitas for b in r.serie.barras] == [0] * 7
    assert r.serie.maximo == 0
    # "Todo" sin visitas: no hay desde dónde empezar el gráfico.
    assert calcular(db, local, "todo").serie.barras == []


def test_visitas_forzadas_y_canjes(db, local, nuevo_cliente, registrar):
    c = nuevo_cliente()
    ayer = AHORA - timedelta(days=1)
    registrar(c, ayer, "sello")
    registrar(c, ayer, "ajuste", 1)  # sello forzado: es visita y además cuenta como forzada
    registrar(c, ayer, "ajuste", -1)  # corrección de un error: no es visita
    registrar(c, ayer, "canje", -10)
    r = calcular(db, local)
    assert (r.visitas, r.visitas_forzadas, r.canjes) == (2, 1, 1)


def test_clientes_nuevos_e_inscritos(db, local, nuevo_cliente):
    nuevo_cliente(creado=AHORA - timedelta(days=3))
    nuevo_cliente(creado=HACE_DOS_MESES)
    r = calcular(db, local, "7d")
    assert (r.clientes_inscritos, r.clientes_nuevos) == (2, 1)
    r = calcular(db, local, "todo")
    assert (r.clientes_inscritos, r.clientes_nuevos) == (2, 2)


def test_recurrentes_usan_todo_el_historial(db, local, nuevo_cliente, registrar):
    viejo = AHORA - timedelta(days=50)
    a, b, c, _ = nuevo_cliente(), nuevo_cliente(), nuevo_cliente(), nuevo_cliente()
    registrar(a, viejo, "sello")
    registrar(a, viejo + timedelta(days=7), "ajuste", 1)  # 2 visitas → recurrente
    registrar(b, viejo, "sello")
    registrar(b, viejo, "canje", -10)  # un canje no es visita → 1 sola
    registrar(c, viejo, "sello")
    registrar(c, viejo, "ajuste", -1)  # un ajuste negativo tampoco → 1 sola
    # Las visitas son de hace 50 días, pero el recurrente cuenta igual en "7 días".
    r = calcular(db, local, "7d")
    assert (r.clientes_inscritos, r.clientes_recurrentes, r.porcentaje_recurrentes) == (4, 1, 25)


def test_porcentaje_recurrentes_se_redondea(db, local, nuevo_cliente, registrar):
    a = nuevo_cliente()
    nuevo_cliente(), nuevo_cliente()
    registrar(a, AHORA - timedelta(days=2))
    registrar(a, AHORA - timedelta(days=1))
    assert calcular(db, local).porcentaje_recurrentes == 33  # 1 de 3


def test_no_mezcla_negocios(db, local, otro_local, nuevo_cliente, registrar):
    ajeno = nuevo_cliente(negocio=otro_local, creado=AHORA - timedelta(days=1), cumple=(20, 11))
    registrar(ajeno, AHORA - timedelta(days=1))
    registrar(ajeno, AHORA - timedelta(hours=1))
    registrar(ajeno, AHORA, "canje", -5)
    r = calcular(db, local, "todo")
    assert (r.clientes_inscritos, r.clientes_nuevos, r.visitas, r.canjes) == (0, 0, 0, 0)
    assert (r.clientes_recurrentes, r.cumpleanos, r.serie.barras) == (0, [], [])


# --- gráfico: visitas por día ---


def test_serie_rellena_los_dias_sin_visitas(db, local, nuevo_cliente, registrar):
    c = nuevo_cliente()
    registrar(c, chile(2026, 11, 12, 10, 0))
    registrar(c, chile(2026, 11, 12, 18, 0))
    registrar(c, chile(2026, 11, 15, 9, 0))
    serie = calcular(db, local, "7d").serie
    assert serie.agrupacion == "dia"
    assert serie.barras[0].inicio == date(2026, 11, 9)
    assert serie.barras[-1].inicio == date(2026, 11, 15)  # hoy
    assert [b.visitas for b in serie.barras] == [0, 0, 0, 2, 0, 0, 1]
    assert serie.maximo == 2


def test_30_dias_son_30_barras(db, local):
    assert len(calcular(db, local, "30d").serie.barras) == 30


def test_el_dia_se_cuenta_en_hora_de_chile(db, local, nuevo_cliente, registrar):
    # 02:30 UTC del 10 de noviembre = 23:30 del 9 en Chile (UTC-3 en verano).
    registrar(nuevo_cliente(), datetime(2026, 11, 10, 2, 30, tzinfo=UTC))
    dias = barras(calcular(db, local, "7d"))
    assert (dias[date(2026, 11, 9)], dias[date(2026, 11, 10)]) == (1, 0)


def test_dias_correctos_con_cambio_de_hora(db, local, nuevo_cliente, registrar):
    # El domingo 5 de abril de 2026 Chile pasa de UTC-3 a UTC-4.
    c = nuevo_cliente(creado=chile(2026, 1, 1))
    registrar(c, chile(2026, 4, 4, 23, 30))  # antes del cambio
    registrar(c, chile(2026, 4, 5, 23, 30))  # después del cambio
    r = calcular(db, local, "7d", ahora=chile(2026, 4, 8, 12, 0))
    dias = barras(r)
    assert len(dias) == 7
    assert (dias[date(2026, 4, 4)], dias[date(2026, 4, 5)], dias[date(2026, 4, 6)]) == (1, 1, 0)


def test_todo_empieza_en_la_primera_visita(db, local, nuevo_cliente, registrar):
    registrar(nuevo_cliente(), chile(2026, 11, 1, 12, 0))
    serie = calcular(db, local, "todo").serie
    assert serie.agrupacion == "dia"
    assert (serie.barras[0].inicio, len(serie.barras)) == (date(2026, 11, 1), 15)


def test_todo_con_muchos_dias_agrupa_por_semana(db, local, nuevo_cliente, registrar):
    c = nuevo_cliente(creado=AHORA - timedelta(days=200))
    for dias_atras in (120, 119, 60, 3, 0):
        registrar(c, AHORA - timedelta(days=dias_atras))
    r = calcular(db, local, "todo")
    assert r.serie.agrupacion == "semana"
    assert all(b.inicio.weekday() == 0 for b in r.serie.barras)  # cada barra parte un lunes
    assert r.serie.barras[-1].inicio == date(2026, 11, 9)  # la semana de hoy
    assert sum(b.visitas for b in r.serie.barras) == r.visitas == 5
    # Semanas seguidas, sin huecos.
    saltos = {(b.inicio - a.inicio).days for a, b in itertools.pairwise(r.serie.barras)}
    assert saltos == {7}


# --- cumpleaños ---


def test_cumpleanos_del_mes_ordenados_por_dia(db, local, nuevo_cliente):
    nuevo_cliente(nombre="Veinte", cumple=(20, 11))
    nuevo_cliente(nombre="Tres", cumple=(3, 11))
    nuevo_cliente(nombre="Diciembre", cumple=(3, 12))
    nuevo_cliente(nombre="Sin fecha")
    assert [c.nombre for c in calcular(db, local).cumpleanos] == ["Tres", "Veinte"]


def test_el_mes_se_toma_en_hora_de_chile(db, local, nuevo_cliente):
    nuevo_cliente(nombre="Noviembre", cumple=(30, 11))
    nuevo_cliente(nombre="Diciembre", cumple=(1, 12))
    # 02:00 UTC del 1 de diciembre = 23:00 del 30 de noviembre en Chile.
    r = calcular(db, local, ahora=datetime(2026, 12, 1, 2, 0, tzinfo=UTC))
    assert [c.nombre for c in r.cumpleanos] == ["Noviembre"]


# --- lista de clientes ---


def test_clientes_ordenados_por_ultima_visita(db, local, nuevo_cliente, registrar):
    antiguo = nuevo_cliente(nombre="Antiguo")
    reciente = nuevo_cliente(nombre="Reciente")
    nuevo_cliente(nombre="Sin visitas B")
    nuevo_cliente(nombre="Sin visitas A")
    registrar(antiguo, AHORA - timedelta(days=30))
    registrar(reciente, AHORA - timedelta(days=40))
    registrar(reciente, AHORA - timedelta(days=1))
    filas = metricas.clientes_del_negocio(db, local.id)
    # Primero el que vino más recientemente; los que nunca vinieron al final, por nombre.
    assert [f.cliente.nombre for f in filas] == [
        "Reciente",
        "Antiguo",
        "Sin visitas A",
        "Sin visitas B",
    ]
    assert [f.visitas for f in filas] == [2, 1, 0, 0]
    assert filas[0].ultima_visita == AHORA - timedelta(days=1)
    assert filas[2].ultima_visita is None


def test_lista_solo_cuenta_visitas(db, local, nuevo_cliente, registrar):
    c = nuevo_cliente()
    registrar(c, AHORA - timedelta(days=5), "sello")
    registrar(c, AHORA - timedelta(days=4), "ajuste", 1)  # forzado: es visita
    registrar(c, AHORA - timedelta(days=3), "ajuste", -1)  # corrección: no
    registrar(c, AHORA - timedelta(days=2), "canje", -10)  # canje: no
    (fila,) = metricas.clientes_del_negocio(db, local.id)
    assert (fila.visitas, fila.ultima_visita) == (2, AHORA - timedelta(days=4))


def test_lista_no_mezcla_negocios(db, local, otro_local, nuevo_cliente, registrar):
    propio = nuevo_cliente(nombre="Propio")
    ajeno = nuevo_cliente(nombre="Ajeno", negocio=otro_local)
    registrar(ajeno, AHORA)
    filas = metricas.clientes_del_negocio(db, local.id)
    assert [(f.cliente.id, f.visitas) for f in filas] == [(propio.id, 0)]
