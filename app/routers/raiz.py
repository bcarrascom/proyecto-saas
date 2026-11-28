"""La raíz del sitio y el favicon."""

from fastapi import APIRouter
from fastapi.responses import FileResponse, RedirectResponse

from app.plantillas import DIR_STATIC

router = APIRouter(include_in_schema=False)


@router.get("/")
def raiz():
    # Quien escribe el dominio a mano es alguien del negocio (los clientes llegan por el QR del
    # local a /n/{slug}). Temporal (303) y no permanente (301): si más adelante hay una landing
    # pública del producto, se cambia sin que los navegadores tengan guardada la redirección.
    return RedirectResponse("/panel", status_code=303)


@router.get("/favicon.ico")
def favicon():
    # Los navegadores lo piden en la raíz aunque la página declare otro ícono: así no hay 404.
    return FileResponse(
        DIR_STATIC / "favicon.ico",
        media_type="image/x-icon",
        headers={"Cache-Control": "public, max-age=604800"},  # 1 semana
    )
