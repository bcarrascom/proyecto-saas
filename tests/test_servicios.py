"""Servicios por sello: la lista del negocio, el sello con servicio, el historial y las métricas."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import select, text

from alembic import command
from app.models import Cliente, Negocio, Servicio, Transaccion
from app.plantillas import fecha_hora
from app.services import metricas, sellos, servicios
from app.services.servicios import ErrorServicios
from scripts import seed_demo
from scripts.crear_negocio import crear_negocio

RAIZ = Path(__file__).resolve().parents[1]
AHORA = datetime(2026, 12, 26, 18, 0, tzinfo=UTC)


@pytest.fixture
def otro_local(db) -> Negocio:
    n = Negocio(
        slug="otra-barberia",
        nombre="Otra Barbería",
        sellos_para_premio=8,
        descripcion_premio="Barba gratis",
        color_fondo="#000000",
        color_texto="#FFFFFF",
        color_etiqueta="#FFFFFF",
    )
    db.add(n)
    db.commit()
    return n


@pytest.fixture
def camila(db, local) -> Cliente:
    c = Cliente(
        negocio_id=local.id,
        nombre="Camila Rojas",
        telefono="+56912345678",
        consentimiento_en=AHORA - timedelta(days=30),
    )
    db.add(c)
    db.commit()
    return c


@pytest.fixture
def lista(db, local) -> dict[str, Servicio]:
    """Corte, Corte + barba y Barba, en ese orden."""
    creados = servicios.asegurar(db, local.id, ["Corte", "Corte + barba", "Barba"])
    return {s.nombre: s for s in creados}


def nombres_activos(db, negocio) -> list[str]:
    db.expire_all()
    return [s.nombre for s in servicios.activos(db, negocio.id)]


def transacciones(db, cliente) -> list[Transaccion]:
    db.expire_all()  # la app escribe con su propia sesión
    return list(
        db.scalars(
            select(Transaccion).where(Transaccion.cliente_id == cliente.id).order_by(Transaccion.id)
        )
    )


# --- la lista de servicios (services/servicios.py) ---


def test_agregar_limpia_el_nombre_y_va_al_final(db, local, lista):
    servicios.agregar(db, local.id, "  Perfilado   de  cejas ")
    assert nombres_activos(db, local) == ["Corte", "Corte + barba", "Barba", "Perfilado de cejas"]


@pytest.mark.parametrize(
    ("nombre", "mensaje"),
    [
        ("   ", "Escribe el nombre"),
        ("x" * 41, "hasta 40 caracteres"),
        ("CORTE", "Ya existe el servicio «Corte»"),
    ],
)
def test_agregar_rechaza(db, local, lista, nombre, mensaje):
    with pytest.raises(ErrorServicios, match=mensaje):
        servicios.agregar(db, local.id, nombre)


def test_agregar_uno_desactivado_lo_reactiva_al_final(db, local, lista):
    servicios.cambiar_activo(db, local.id, lista["Corte"].id, False)
    assert nombres_activos(db, local) == ["Corte + barba", "Barba"]

    reactivado = servicios.agregar(db, local.id, "corte")
    assert reactivado.id == lista["Corte"].id  # el mismo: su historial no se parte en dos
    assert nombres_activos(db, local) == ["Corte + barba", "Barba", "Corte"]


def test_el_mismo_nombre_en_otro_negocio_no_choca(db, local, otro_local, lista):
    servicios.agregar(db, otro_local.id, "Corte")
    assert nombres_activos(db, otro_local) == ["Corte"]


def test_tope_de_servicios_activos(db, local):
    for i in range(servicios.MAXIMO_ACTIVOS):
        servicios.agregar(db, local.id, f"Servicio {i}")
    with pytest.raises(ErrorServicios, match="máximo"):
        servicios.agregar(db, local.id, "Uno más")


def test_renombrar(db, local, lista):
    servicios.renombrar(db, local.id, lista["Barba"].id, "Barba completa")
    servicios.renombrar(db, local.id, lista["Corte"].id, "CORTE")  # solo mayúsculas: se permite
    assert nombres_activos(db, local) == ["CORTE", "Corte + barba", "Barba completa"]

    with pytest.raises(ErrorServicios, match="Ya existe"):
        servicios.renombrar(db, local.id, lista["Corte + barba"].id, "corte")


def test_renombrar_avisa_si_choca_con_uno_desactivado(db, local, lista):
    servicios.cambiar_activo(db, local.id, lista["Barba"].id, False)
    with pytest.raises(ErrorServicios, match=r"«Barba» \(desactivado\)"):
        servicios.renombrar(db, local.id, lista["Corte"].id, "barba")


def test_mover(db, local, lista):
    servicios.mover(db, local.id, lista["Barba"].id, "arriba")
    assert nombres_activos(db, local) == ["Corte", "Barba", "Corte + barba"]
    servicios.mover(db, local.id, lista["Corte"].id, "abajo")
    assert nombres_activos(db, local) == ["Barba", "Corte", "Corte + barba"]
    # En el borde no pasa nada (ni error).
    servicios.mover(db, local.id, lista["Barba"].id, "arriba")
    servicios.mover(db, local.id, lista["Corte + barba"].id, "abajo")
    assert nombres_activos(db, local) == ["Barba", "Corte", "Corte + barba"]


def test_mover_rechaza_desactivados_y_direcciones_raras(db, local, lista):
    servicios.cambiar_activo(db, local.id, lista["Barba"].id, False)
    with pytest.raises(ErrorServicios, match="activos"):
        servicios.mover(db, local.id, lista["Barba"].id, "arriba")
    with pytest.raises(ErrorServicios, match="Dirección"):
        servicios.mover(db, local.id, lista["Corte"].id, "al-medio")


def test_desactivar_y_reactivar(db, local, lista):
    servicios.cambiar_activo(db, local.id, lista["Corte"].id, False)
    assert nombres_activos(db, local) == ["Corte + barba", "Barba"]
    assert [s.nombre for s in servicios.desactivados(db, local.id)] == ["Corte"]
    assert servicios.hay_servicios(db, local.id)

    servicios.cambiar_activo(db, local.id, lista["Corte"].id, True)
    assert nombres_activos(db, local) == ["Corte + barba", "Barba", "Corte"]
    assert servicios.desactivados(db, local.id) == []


@pytest.mark.parametrize("servicio_id", [0, -1, 2**31, 10**20])
def test_ids_invalidos_son_no_existe(db, local, servicio_id):
    with pytest.raises(ErrorServicios, match="no existe"):
        servicios.renombrar(db, local.id, servicio_id, "X")


def test_no_se_toca_un_servicio_de_otro_negocio(db, local, otro_local, lista):
    for accion in (
        lambda: servicios.renombrar(db, otro_local.id, lista["Corte"].id, "Mío"),
        lambda: servicios.mover(db, otro_local.id, lista["Corte"].id, "abajo"),
        lambda: servicios.cambiar_activo(db, otro_local.id, lista["Corte"].id, False),
    ):
        with pytest.raises(ErrorServicios, match="no existe"):
            accion()
    assert nombres_activos(db, local) == ["Corte", "Corte + barba", "Barba"]


def test_asegurar_no_duplica(db, local, lista):
    servicios.asegurar(db, local.id, ["corte", "Barba", "Perfilado"])
    assert nombres_activos(db, local) == ["Corte", "Corte + barba", "Barba", "Perfilado"]


# --- sumar sello con servicio (services/sellos.py) ---


def test_sumar_sello_guarda_el_servicio(db, local, cajero, camila, lista):
    t = sellos.sumar_sello(db, camila.id, cajero, servicio_id=lista["Barba"].id, ahora=AHORA)
    assert t.servicio_id == lista["Barba"].id and t.tipo == "sello"


def test_sello_forzado_tambien_lleva_servicio(db, local, cajero, camila, lista):
    sellos.sumar_sello(db, camila.id, cajero, ahora=AHORA)
    t = sellos.sumar_sello(
        db,
        camila.id,
        cajero,
        forzar=True,
        servicio_id=lista["Corte"].id,
        ahora=AHORA + timedelta(minutes=5),
    )
    assert (t.tipo, t.servicio_id) == ("ajuste", lista["Corte"].id)


def test_servicio_de_otro_negocio_o_desactivado_se_rechaza(
    db, local, otro_local, cajero, camila, lista
):
    ajeno = servicios.agregar(db, otro_local.id, "Tintura")
    servicios.cambiar_activo(db, local.id, lista["Barba"].id, False)

    for servicio_id in (ajeno.id, lista["Barba"].id, 999_999):
        with pytest.raises(sellos.ServicioInvalido):
            sellos.sumar_sello(db, camila.id, cajero, servicio_id=servicio_id, ahora=AHORA)
    assert transacciones(db, camila) == []
    db.refresh(camila)
    assert camila.sellos_actuales == 0


def test_historial_mas_reciente_primero_y_con_limite(db, local, cajero, camila, lista):
    for i in range(5):
        sellos.sumar_sello(
            db,
            camila.id,
            cajero,
            servicio_id=lista["Corte"].id if i % 2 else None,
            ahora=AHORA + timedelta(days=i),
        )
    h = sellos.historial(db, camila, limite=3)
    assert [t.creado_en for t in h] == [AHORA + timedelta(days=d) for d in (4, 3, 2)]
    assert [t.servicio.nombre if t.servicio else None for t in h] == [None, "Corte", None]
    assert h[0].usuario.nombre == "Pedro"


# --- ficha del cliente en el panel ---


def ficha(navegador, cliente) -> str:
    return navegador.get(f"/panel/cliente/{cliente.serial}").text


def sellar(navegador, csrf, cliente, **datos):
    token = csrf(navegador, "/panel")
    return navegador.post(f"/panel/cliente/{cliente.serial}/sello", data={"csrf": token, **datos})


def test_sin_servicios_la_ficha_queda_como_antes(con_sesion, camila):
    html = ficha(con_sesion, camila)
    assert "+1 sello" in html and "¿Qué servicio fue?" not in html


def test_con_servicios_un_boton_por_servicio(con_sesion, camila, lista):
    html = ficha(con_sesion, camila)
    assert "¿Qué servicio fue?" in html
    for s in lista.values():
        assert f'name="servicio" value="{s.id}"' in html
    assert "Otro servicio · +1 sello" in html
    # El orden de la lista es el orden de los botones.
    assert html.index(">Corte<") < html.index(">Corte + barba<") < html.index(">Barba<")


def test_un_desactivado_no_aparece_en_la_ficha(db, local, con_sesion, camila, lista):
    servicios.cambiar_activo(db, local.id, lista["Barba"].id, False)
    assert f'value="{lista["Barba"].id}"' not in ficha(con_sesion, camila)


def test_sellar_con_servicio_desde_el_panel(db, con_sesion, csrf, camila, lista):
    html = sellar(con_sesion, csrf, camila, servicio=str(lista["Corte + barba"].id)).text
    assert "Sello sumado · Corte + barba" in html
    assert [t.servicio_id for t in transacciones(db, camila)] == [lista["Corte + barba"].id]


@pytest.mark.parametrize("valor", ["otro", ""])
def test_otro_servicio_suma_sin_servicio(db, con_sesion, csrf, camila, lista, valor):
    html = sellar(con_sesion, csrf, camila, servicio=valor).text
    assert "Sello sumado" in html
    assert [t.servicio_id for t in transacciones(db, camila)] == [None]


@pytest.mark.parametrize("valor", ["abc", "²", "99999999999999999999", "-1"])
def test_un_servicio_mal_formado_no_suma(db, con_sesion, csrf, camila, lista, valor):
    html = sellar(con_sesion, csrf, camila, servicio=valor).text
    assert "No se sumó el sello" in html and "ya no está disponible" in html
    assert transacciones(db, camila) == []


def test_servicio_de_otro_negocio_desde_el_panel(db, otro_local, con_sesion, csrf, camila, lista):
    ajeno = servicios.agregar(db, otro_local.id, "Tintura")
    html = sellar(con_sesion, csrf, camila, servicio=str(ajeno.id)).text
    assert "ya no está disponible" in html
    assert transacciones(db, camila) == []


def test_forzar_pide_el_servicio(db, con_sesion, csrf, camila, lista):
    sellar(con_sesion, csrf, camila, servicio=str(lista["Corte"].id))
    html = ficha(con_sesion, camila)
    assert 'select id="servicio-forzado" name="servicio" required' in html
    assert '<option value="otro">Otro servicio</option>' in html

    html = sellar(con_sesion, csrf, camila, forzar="si", servicio=str(lista["Barba"].id)).text
    assert "Sello forzado · Barba" in html
    assert [(t.tipo, t.servicio_id) for t in transacciones(db, camila)] == [
        ("sello", lista["Corte"].id),
        ("ajuste", lista["Barba"].id),
    ]


def test_forzar_sin_servicios_no_muestra_selector(con_sesion, csrf, camila):
    sellar(con_sesion, csrf, camila)
    html = ficha(con_sesion, camila)
    assert "Forzar sello" in html and "servicio-forzado" not in html


def test_el_historial_lo_ve_el_administrador_y_no_el_empleado(
    db, navegador, entrar, cajero, encargado, csrf, camila, lista
):
    entrar(navegador, cajero.email)
    sellar(navegador, csrf, camila, servicio=str(lista["Barba"].id))
    assert "Historial" not in ficha(navegador, camila)

    entrar(navegador, encargado.email)
    html = ficha(navegador, camila)
    assert "Historial" in html
    assert "Sello · Barba" in html and "Pedro" in html  # qué y quién


def test_el_historial_muestra_forzados_canjes_y_servicios_desactivados(
    db, local, con_sesion_encargado, encargado, camila, lista
):
    sellos.sumar_sello(db, camila.id, encargado, servicio_id=lista["Corte"].id, ahora=AHORA)
    sellos.sumar_sello(db, camila.id, encargado, forzar=True, ahora=AHORA + timedelta(minutes=1))
    camila.sellos_actuales = local.sellos_para_premio
    db.commit()
    sellos.canjear(db, camila.id, encargado, ahora=AHORA + timedelta(minutes=2))
    servicios.cambiar_activo(db, local.id, lista["Corte"].id, False)

    html = ficha(con_sesion_encargado, camila)
    assert "Canje de premio" in html
    assert "historial__fila--forzado" in html and "Sello forzado" in html
    assert "Sello · Corte" in html  # aunque esté desactivado, el historial conserva el nombre


def test_negocio_que_muestra_el_historial_al_empleado(db, local, con_sesion, camila):
    local.permisos = {"ver_historial": "empleado"}
    db.commit()
    html = ficha(con_sesion, camila)
    assert "Historial" in html and "Todavía no tiene movimientos" in html


# --- página /dueno/servicios ---


def accion(navegador, csrf, url, **datos):
    token = csrf(navegador, "/panel")
    return navegador.post(url, data={"csrf": token, **datos})


def test_el_empleado_no_entra_ni_ve_el_menu(con_sesion):
    assert 'href="/dueno/servicios"' not in con_sesion.get("/panel").text
    r = con_sesion.get("/dueno/servicios", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/panel")


def test_el_empleado_no_puede_editar_con_un_formulario_armado(db, local, con_sesion, csrf, lista):
    r = con_sesion.post(
        f"/dueno/servicios/{lista['Corte'].id}/activo",
        data={"csrf": csrf(con_sesion, "/panel"), "activo": "no"},
        follow_redirects=False,
    )
    assert (r.status_code, r.headers["location"]) == (303, "/panel")
    assert nombres_activos(db, local) == ["Corte", "Corte + barba", "Barba"]


def test_el_administrador_ve_la_lista(con_sesion_encargado, lista):
    html = con_sesion_encargado.get("/dueno/servicios").text
    assert 'href="/dueno/servicios" aria-current="page"' in html
    assert html.index(">Corte<") < html.index(">Corte + barba<") < html.index(">Barba<")


def test_lista_vacia_explica_que_pasa(con_sesion_encargado):
    html = con_sesion_encargado.get("/dueno/servicios").text
    assert "Todavía no hay servicios" in html


def test_flujo_completo_de_la_lista(db, local, con_sesion_encargado, csrf):
    nav = con_sesion_encargado
    html = accion(nav, csrf, "/dueno/servicios", nombre="Corte").text
    assert "«Corte» agregado" in html
    accion(nav, csrf, "/dueno/servicios", nombre="Barba")
    corte, barba = servicios.activos(db, local.id)

    html = accion(nav, csrf, "/dueno/servicios", nombre="corte").text
    assert "Ya existe el servicio «Corte»" in html

    html = accion(nav, csrf, f"/dueno/servicios/{barba.id}/nombre", nombre="Barba completa").text
    assert "Ahora se llama «Barba completa»" in html

    accion(nav, csrf, f"/dueno/servicios/{barba.id}/mover", direccion="arriba")
    assert nombres_activos(db, local) == ["Barba completa", "Corte"]

    html = accion(nav, csrf, f"/dueno/servicios/{corte.id}/activo", activo="no").text
    assert "desactivado" in html and "Desactivados" in html
    assert nombres_activos(db, local) == ["Barba completa"]

    html = accion(nav, csrf, f"/dueno/servicios/{corte.id}/activo", activo="si").text
    assert "volvió a la lista" in html
    assert nombres_activos(db, local) == ["Barba completa", "Corte"]


def test_no_toca_servicios_de_otro_negocio(db, otro_local, con_sesion_encargado, csrf):
    ajeno = servicios.agregar(db, otro_local.id, "Tintura")
    html = accion(
        con_sesion_encargado, csrf, f"/dueno/servicios/{ajeno.id}/nombre", nombre="Robado"
    ).text
    assert "Ese servicio no existe" in html
    assert nombres_activos(db, otro_local) == ["Tintura"]


def test_sin_csrf_no_cambia_nada(db, local, con_sesion_encargado):
    r = con_sesion_encargado.post("/dueno/servicios", data={"nombre": "Corte"})
    assert r.status_code == 403
    assert nombres_activos(db, local) == []


def test_negocio_donde_solo_el_dueno_edita_servicios(db, local, con_sesion_encargado):
    local.permisos = {"editar_servicios": "dueno"}
    db.commit()
    html = con_sesion_encargado.get("/panel").text
    assert 'href="/dueno"' in html and 'href="/dueno/servicios"' not in html
    r = con_sesion_encargado.get("/dueno/servicios", follow_redirects=False)
    assert r.headers["location"] == "/panel"


def test_menu_solo_con_servicios_si_no_puede_ver_metricas(db, local, con_sesion_encargado):
    local.permisos = {"ver_metricas": "dueno"}
    db.commit()
    html = con_sesion_encargado.get("/panel").text
    assert 'href="/dueno/servicios"' in html and 'href="/dueno"' not in html


# --- métricas por servicio ---


def test_sin_lista_de_servicios_no_hay_bloque(db, local, con_sesion_dueno):
    assert metricas.resumen(db, local.id, metricas.periodo("todo")).por_servicio is None
    assert "Visitas por servicio" not in con_sesion_dueno.get("/dueno").text


def test_visitas_por_servicio(db, local, cajero, lista):
    def cliente(n):
        c = Cliente(
            negocio_id=local.id, nombre=f"C{n}", telefono=f"+5699000000{n}", consentimiento_en=AHORA
        )
        db.add(c)
        db.commit()
        return c

    def visita(c, servicio, dias_atras, **extra):
        momento = AHORA - timedelta(days=dias_atras)
        sid = lista[servicio].id if servicio else None
        sellos.sumar_sello(db, c.id, cajero, servicio_id=sid, ahora=momento, **extra)

    a, b, c = cliente(1), cliente(2), cliente(3)
    # En orden cronológico: el cooldown se cuenta desde la última visita.
    visita(b, "Corte + barba", 60)  # fuera de los últimos 30 días
    visita(c, "Corte", 2)
    visita(a, None, 2)
    visita(a, "Corte", 2, forzar=True)  # un forzado también es visita
    visita(a, "Barba", 1)
    visita(b, "Barba", 1)
    a.sellos_actuales = local.sellos_para_premio
    db.commit()
    sellos.canjear(db, a.id, cajero, ahora=AHORA)  # un canje no es visita
    # Renombrar no parte el servicio en dos.
    servicios.renombrar(db, local.id, lista["Barba"].id, "Barba clásica")

    r = metricas.resumen(db, local.id, metricas.periodo("30d"), ahora=AHORA)
    assert [(f.nombre, f.visitas, f.porcentaje) for f in r.por_servicio] == [
        ("Barba clásica", 2, 40),
        ("Corte", 2, 40),
        (None, 1, 20),  # sin servicio, siempre al final
    ]

    todo = metricas.resumen(db, local.id, metricas.periodo("todo"), ahora=AHORA)
    assert sum(f.visitas for f in todo.por_servicio) == todo.visitas == 6


def test_con_lista_pero_sin_visitas(db, local, lista, con_sesion_dueno):
    assert metricas.resumen(db, local.id, metricas.periodo("7d")).por_servicio == []
    html = con_sesion_dueno.get("/dueno?periodo=7d").text
    assert "Visitas por servicio" in html and "Todavía no hay visitas" in html


def test_el_bloque_en_el_panel(db, local, con_sesion_dueno, dueno, lista):
    c = Cliente(negocio_id=local.id, nombre="C", telefono="+56990000001", consentimiento_en=AHORA)
    db.add(c)
    db.commit()
    sellos.sumar_sello(db, c.id, dueno, servicio_id=lista["Corte"].id)
    html = con_sesion_dueno.get("/dueno").text
    assert "Visitas por servicio" in html
    assert "Corte" in html and 'style="width: 100%"' in html


# --- scripts ---


def test_crear_negocio_con_servicios(db):
    datos = dict(
        nombre="Barbería Juan",
        sellos_para_premio=10,
        descripcion_premio="Corte gratis",
        color_fondo="#111111",
    )
    n = crear_negocio(db, "barberia-juan", servicios=["Corte", "Barba"], **datos)
    assert nombres_activos(db, n) == ["Corte", "Barba"]

    crear_negocio(db, "barberia-juan", actualizar=True, servicios=["barba", "Perfilado"])
    assert nombres_activos(db, n) == ["Corte", "Barba", "Perfilado"]


def test_crear_negocio_con_servicio_invalido_no_crea_nada(db):
    with pytest.raises(ValueError, match="Servicio inválido"):
        crear_negocio(
            db,
            "barberia-juan",
            nombre="Barbería Juan",
            sellos_para_premio=10,
            descripcion_premio="Corte gratis",
            color_fondo="#111111",
            servicios=["Corte", "   "],
        )
    assert db.scalar(select(Negocio)) is None


def test_crear_negocio_cli_imprime_los_servicios(db, capsys):
    from scripts.crear_negocio import main

    codigo = main(
        [
            "--slug=barberia-juan",
            "--nombre=Barbería Juan",
            "--sellos=10",
            "--premio=Corte gratis",
            "--color-fondo=#111111",
            "--servicio=Corte",
            "--servicio=Corte + barba",
        ]
    )
    assert codigo == 0
    assert "Servicios: Corte, Corte + barba" in capsys.readouterr().out


def test_seed_demo_con_servicios(db):
    seed_demo.sembrar(db, ahora=AHORA, password="clave-demo-123")
    negocio = db.scalar(select(Negocio).where(Negocio.slug == seed_demo.SLUG))
    assert nombres_activos(db, negocio) == list(seed_demo.SERVICIOS)

    visitas = db.execute(
        select(Transaccion.tipo, Transaccion.servicio_id).where(Transaccion.cantidad > 0)
    ).all()
    con_servicio = [s for _, s in visitas if s is not None]
    assert len(con_servicio) > 0.85 * len(visitas)  # ~95%; el resto, "Otro servicio"
    assert len(set(con_servicio)) == len(seed_demo.SERVICIOS)
    canjes = db.scalars(select(Transaccion.servicio_id).where(Transaccion.tipo == "canje")).all()
    assert canjes and all(s is None for s in canjes)

    # --reset borra también los servicios del demo.
    assert seed_demo.borrar_demo(db)
    assert db.scalar(select(Servicio)) is None


# --- migración 0003 ---


def test_migracion_se_puede_revertir_sin_perder_visitas(db, local, cajero, camila, lista):
    sellos.sumar_sello(db, camila.id, cajero, servicio_id=lista["Corte"].id, ahora=AHORA)
    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ / "alembic"))
    db.close()
    try:
        command.downgrade(config, "0002")
        with db.bind.begin() as conn:
            assert conn.scalar(text("SELECT count(*) FROM transacciones")) == 1
            assert conn.scalar(text("SELECT to_regclass('servicios')")) is None
    finally:
        command.upgrade(config, "head")
    with db.bind.begin() as conn:
        assert conn.scalar(text("SELECT servicio_id FROM transacciones")) is None


# --- plantillas ---


def test_fecha_hora():
    # 18:00 UTC = 15:00 en Chile (verano, UTC-3).
    assert fecha_hora(AHORA, ahora=AHORA) == "26 dic, 15:00"
    assert fecha_hora(AHORA - timedelta(days=365), ahora=AHORA) == "26 dic 2025, 15:00"
