import struct

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_raiz_lleva_al_panel():
    r = client.get("/", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/panel")


def test_favicon_ico():
    r = client.get("/favicon.ico")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/x-icon"
    assert "max-age" in r.headers["cache-control"]
    # Cabecera ICO: reservado 0, tipo 1 (ícono) y las 3 medidas (16, 32 y 48 px).
    assert struct.unpack("<HHH", r.content[:6]) == (0, 1, 3)


def test_iconos_estaticos():
    svg = client.get("/static/favicon.svg")
    assert svg.status_code == 200
    assert svg.headers["content-type"].startswith("image/svg+xml")
    png = client.get("/static/apple-touch-icon.png")
    assert png.status_code == 200
    assert png.content.startswith(b"\x89PNG")
    assert struct.unpack(">II", png.content[16:24]) == (180, 180)  # ancho y alto en el IHDR


def test_las_paginas_declaran_los_iconos():
    html = client.get("/privacidad").text
    assert '<link rel="icon" href="/favicon.ico"' in html
    assert '<link rel="icon" href="/static/favicon.svg"' in html
    assert '<link rel="apple-touch-icon" href="/static/apple-touch-icon.png">' in html
