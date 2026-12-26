import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Cliente, Negocio, Transaccion, UsuarioNegocio
from app.services import sellos
from app.services.sellos import (
    ClienteNoEncontrado,
    CooldownActivo,
    SellosInsuficientes,
    TarjetaLlena,
)

T0 = datetime(2026, 11, 2, 15, 0, tzinfo=UTC)


def crear_negocio(db, slug="barberia", sellos_para_premio=3, minutos=60) -> Negocio:
    negocio = Negocio(
        slug=slug,
        nombre=f"Negocio {slug}",
        sellos_para_premio=sellos_para_premio,
        descripcion_premio="Corte gratis",
        color_fondo="#111111",
        color_texto="#FFFFFF",
        color_etiqueta="#CCCCCC",
        minutos_entre_sellos=minutos,
    )
    db.add(negocio)
    db.commit()
    return negocio


def crear_usuario(db, negocio, email="staff@test.cl") -> UsuarioNegocio:
    usuario = UsuarioNegocio(
        negocio_id=negocio.id, email=email, hash_password="x", nombre="Staff", rol="empleado"
    )
    db.add(usuario)
    db.commit()
    return usuario


def crear_cliente(db, negocio, sellos_actuales=0, telefono="+56911111111") -> Cliente:
    cliente = Cliente(
        negocio_id=negocio.id,
        nombre="Juan",
        telefono=telefono,
        sellos_actuales=sellos_actuales,
        consentimiento_en=T0,
    )
    db.add(cliente)
    db.commit()
    return cliente


@pytest.fixture
def escenario(db):
    negocio = crear_negocio(db)
    return negocio, crear_usuario(db, negocio), crear_cliente(db, negocio)


def recargar(db, cliente) -> Cliente:
    db.expire_all()
    return db.get(Cliente, cliente.id)


# --- sumar_sello ---


def test_sumar_sello_registra_transaccion_y_actualiza_pase(db, escenario):
    _, usuario, cliente = escenario

    t = sellos.sumar_sello(db, cliente.id, usuario, ahora=T0)

    cliente = recargar(db, cliente)
    assert (t.tipo, t.cantidad, t.usuario_negocio_id) == ("sello", 1, usuario.id)
    assert cliente.sellos_actuales == 1
    assert cliente.pase_actualizado_en == T0


def test_cooldown_rechaza_segundo_sello(db, escenario):
    _, usuario, cliente = escenario
    sellos.sumar_sello(db, cliente.id, usuario, ahora=T0)

    with pytest.raises(CooldownActivo) as error:
        sellos.sumar_sello(db, cliente.id, usuario, ahora=T0 + timedelta(minutes=20))

    assert error.value.minutos_restantes == 40
    assert recargar(db, cliente).sellos_actuales == 1


def test_cooldown_se_libera_al_cumplirse_el_plazo(db, escenario):
    _, usuario, cliente = escenario
    sellos.sumar_sello(db, cliente.id, usuario, ahora=T0)

    t = sellos.sumar_sello(db, cliente.id, usuario, ahora=T0 + timedelta(minutes=60))

    assert t.tipo == "sello"
    assert recargar(db, cliente).sellos_actuales == 2


def test_cooldown_cero_permite_sellos_seguidos(db):
    negocio = crear_negocio(db, minutos=0)
    cliente = crear_cliente(db, negocio)

    sellos.sumar_sello(db, cliente.id, None, ahora=T0)
    sellos.sumar_sello(db, cliente.id, None, ahora=T0)

    assert recargar(db, cliente).sellos_actuales == 2


def test_forzar_en_cooldown_registra_ajuste(db, escenario):
    _, usuario, cliente = escenario
    sellos.sumar_sello(db, cliente.id, usuario, ahora=T0)

    t = sellos.sumar_sello(
        db, cliente.id, usuario, forzar=True, nota="volvió en la tarde", ahora=T0
    )

    assert (t.tipo, t.cantidad, t.nota) == ("ajuste", 1, "volvió en la tarde")
    assert recargar(db, cliente).sellos_actuales == 2


def test_forzar_sin_cooldown_registra_sello_normal(db, escenario):
    _, usuario, cliente = escenario

    t = sellos.sumar_sello(db, cliente.id, usuario, forzar=True, ahora=T0)

    assert t.tipo == "sello"


def test_el_ajuste_tambien_activa_cooldown(db, escenario):
    _, usuario, cliente = escenario
    sellos.sumar_sello(db, cliente.id, usuario, ahora=T0)
    sellos.sumar_sello(db, cliente.id, usuario, forzar=True, ahora=T0 + timedelta(minutes=30))

    with pytest.raises(CooldownActivo):
        sellos.sumar_sello(db, cliente.id, usuario, ahora=T0 + timedelta(minutes=61))


def test_tarjeta_llena_rechaza_sello_aunque_se_fuerce(db):
    negocio = crear_negocio(db, sellos_para_premio=3)
    cliente = crear_cliente(db, negocio, sellos_actuales=3)

    with pytest.raises(TarjetaLlena):
        sellos.sumar_sello(db, cliente.id, None, forzar=True, ahora=T0)

    assert recargar(db, cliente).sellos_actuales == 3


def test_usuario_de_otro_negocio_no_puede_sumar(db, escenario):
    _, _, cliente = escenario
    otro = crear_negocio(db, slug="otro")
    intruso = crear_usuario(db, otro, email="intruso@test.cl")

    with pytest.raises(ClienteNoEncontrado):
        sellos.sumar_sello(db, cliente.id, intruso, ahora=T0)


def test_cliente_inexistente(db):
    with pytest.raises(ClienteNoEncontrado):
        sellos.sumar_sello(db, 999, None, ahora=T0)


# --- canjear ---


def test_canje_resta_sellos_y_suma_premio(db):
    negocio = crear_negocio(db, sellos_para_premio=3)
    cliente = crear_cliente(db, negocio, sellos_actuales=3)

    t = sellos.canjear(db, cliente.id, None, ahora=T0)

    cliente = recargar(db, cliente)
    assert (t.tipo, t.cantidad) == ("canje", -3)
    assert (cliente.sellos_actuales, cliente.premios_canjeados) == (0, 1)
    assert cliente.pase_actualizado_en == T0


def test_canje_sin_sellos_suficientes(db, escenario):
    _, usuario, cliente = escenario

    with pytest.raises(SellosInsuficientes):
        sellos.canjear(db, cliente.id, usuario, ahora=T0)

    assert recargar(db, cliente).premios_canjeados == 0


def test_ciclo_completo_y_suma_de_cantidades(db, escenario):
    """La suma de 'cantidad' de las transacciones siempre coincide con sellos_actuales."""
    _, usuario, cliente = escenario
    for dia in range(4):
        momento = T0 + timedelta(days=dia)
        if dia == 3:
            sellos.canjear(db, cliente.id, usuario, ahora=momento)
        else:
            sellos.sumar_sello(db, cliente.id, usuario, ahora=momento)
    sellos.sumar_sello(db, cliente.id, usuario, ahora=T0 + timedelta(days=4))

    cliente = recargar(db, cliente)
    suma = db.scalar(
        select(func.sum(Transaccion.cantidad)).where(Transaccion.cliente_id == cliente.id)
    )
    assert cliente.sellos_actuales == suma == 1
    assert cliente.premios_canjeados == 1


# --- textos del pase ---


def test_texto_visible_y_premio_disponible(db):
    negocio = crear_negocio(db, sellos_para_premio=3)
    cliente = crear_cliente(db, negocio, sellos_actuales=2)
    assert (sellos.texto_sellos(cliente), sellos.premio_disponible(cliente)) == ("2/3", False)

    sellos.sumar_sello(db, cliente.id, None, ahora=T0)
    cliente = recargar(db, cliente)
    assert (sellos.texto_sellos(cliente), sellos.premio_disponible(cliente)) == ("3/3", True)


# --- concurrencia ---


@pytest.fixture
def ventana_de_carrera(monkeypatch):
    """Pausa tras cada lectura que decide la regla (cliente y cooldown), para que los hilos
    coincidan siempre en la zona crítica.

    Con FOR UPDATE el segundo hilo espera el commit del primero; sin el lock, ambos
    decidirían con el estado viejo y el test fallaría de forma determinista.
    """
    for nombre in ("_bloquear_cliente", "_minutos_de_cooldown"):
        original = getattr(sellos, nombre)

        def con_pausa(*args, _original=original, **kwargs):
            resultado = _original(*args, **kwargs)
            time.sleep(0.2)
            return resultado

        monkeypatch.setattr(sellos, nombre, con_pausa)


def _en_paralelo(funcion, veces=2):
    """Ejecuta funcion(sesion) en varios hilos a la vez, cada uno con su propia sesión."""
    barrera = threading.Barrier(veces)
    resultados = []

    def trabajo():
        with SessionLocal() as sesion:
            barrera.wait()
            try:
                funcion(sesion)
                resultados.append("ok")
            except Exception as e:  # noqa: BLE001
                resultados.append(type(e).__name__)

    hilos = [threading.Thread(target=trabajo) for _ in range(veces)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=10)
    return sorted(resultados)


def test_dos_sellos_simultaneos_no_se_duplican(db, escenario, ventana_de_carrera):
    _, usuario, cliente = escenario

    resultados = _en_paralelo(lambda s: sellos.sumar_sello(s, cliente.id, usuario, ahora=T0))

    assert resultados == ["CooldownActivo", "ok"]
    assert recargar(db, cliente).sellos_actuales == 1
    total = db.scalar(select(func.count()).select_from(Transaccion))
    assert total == 1


def test_dos_canjes_simultaneos_solo_uno_procede(db, ventana_de_carrera):
    negocio = crear_negocio(db, sellos_para_premio=3)
    cliente = crear_cliente(db, negocio, sellos_actuales=3)

    resultados = _en_paralelo(lambda s: sellos.canjear(s, cliente.id, None, ahora=T0))

    assert resultados == ["SellosInsuficientes", "ok"]
    cliente = recargar(db, cliente)
    assert (cliente.sellos_actuales, cliente.premios_canjeados) == (0, 1)
