from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models import Cliente, Negocio, Transaccion, UsuarioNegocio
from scripts import seed_demo
from scripts.crear_negocio import crear_negocio

AHORA = datetime(2026, 11, 2, 21, 0, tzinfo=UTC)


@pytest.fixture
def demo(db):
    return seed_demo.sembrar(db, ahora=AHORA, password="clave-demo-123")


def _negocio_demo(db) -> Negocio:
    return db.scalar(select(Negocio).where(Negocio.slug == seed_demo.SLUG))


def test_seed_deja_datos_para_mostrar(demo):
    assert 70 <= demo.clientes <= 80
    assert demo.sellos >= 200
    assert demo.canjes >= 1
    assert demo.ajustes >= 1
    assert demo.cumpleanos_mes >= 7


def test_un_usuario_demo_por_rol_y_todos_registran_visitas(db, demo):
    usuarios = {u.email: u.rol for u in db.scalars(select(UsuarioNegocio))}
    assert usuarios == {
        "dueno@barberia-demo.cl": "dueno",
        "encargado@barberia-demo.cl": "administrador",
        "barbero@barberia-demo.cl": "empleado",
    }
    quienes = set(db.scalars(select(Transaccion.usuario_negocio_id).distinct()))
    assert len(quienes) == 3


def test_historial_dentro_del_periodo_y_en_horario(db, demo):
    fechas = db.scalars(select(Transaccion.creado_en)).all()

    assert min(fechas) >= AHORA - timedelta(days=seed_demo.DIAS_DE_HISTORIA)
    assert max(fechas) <= AHORA
    for f in fechas:
        local = f.astimezone(seed_demo.HORA_CHILE)
        assert local.weekday() != 6, "los domingos está cerrado"
        assert seed_demo.HORA_APERTURA <= local.hour < seed_demo.HORA_CIERRE


def test_hay_actividad_en_los_ultimos_7_dias(db, demo):
    recientes = db.scalar(
        select(func.count())
        .select_from(Transaccion)
        .where(Transaccion.creado_en >= AHORA - timedelta(days=7))
    )
    assert recientes >= 5


def test_sellos_actuales_coinciden_con_el_historial(db, demo):
    """Invariante del servicio: suma de cantidades = sellos_actuales, cliente por cliente."""
    sumas = dict(
        db.execute(
            select(Transaccion.cliente_id, func.sum(Transaccion.cantidad)).group_by(
                Transaccion.cliente_id
            )
        ).all()
    )
    for cliente in db.scalars(select(Cliente)):
        assert cliente.sellos_actuales == sumas[cliente.id]
        assert 0 <= cliente.sellos_actuales <= 10


def test_es_reproducible_con_la_misma_semilla(db):
    a = seed_demo.sembrar(db, ahora=AHORA, password="x" * 10)
    seed_demo.borrar_demo(db)
    b = seed_demo.sembrar(db, ahora=AHORA, password="x" * 10)
    assert a == b


def test_borrar_demo_no_toca_otros_negocios(db, demo):
    crear_negocio(
        db,
        "barberia-real",
        nombre="Barbería Real",
        sellos_para_premio=10,
        descripcion_premio="Corte gratis",
        color_fondo="#000000",
    )

    assert seed_demo.borrar_demo(db) is True

    assert _negocio_demo(db) is None
    assert db.scalar(select(func.count()).select_from(Cliente)) == 0
    assert db.scalar(select(Negocio.slug)) == "barberia-real"
    assert seed_demo.borrar_demo(db) is False
