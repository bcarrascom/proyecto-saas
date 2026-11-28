"""Panel del dueño: métricas del negocio (solo rol 'dueno', siempre de su propio negocio)."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.auth import DuenoActual
from app.db import SesionBD
from app.graficos import grafico_barras
from app.plantillas import SIN_CACHE, templates
from app.services import metricas

router = APIRouter(prefix="/dueno")


@router.get("", response_class=HTMLResponse)
def tablero(request: Request, usuario: DuenoActual, db: SesionBD, periodo: str | None = None):
    # El período va en la URL (?periodo=7d) para poder compartir o recargar la vista; un valor
    # desconocido cae en el por defecto en vez de dar error.
    p = metricas.periodo(periodo)
    resumen = metricas.resumen(db, usuario.negocio_id, p)
    return templates.TemplateResponse(
        request,
        "dueno/metricas.html",
        {
            "usuario": usuario,
            "negocio": usuario.negocio,
            "seccion": "metricas",
            "periodos": metricas.PERIODOS,
            "r": resumen,
            "grafico": grafico_barras(resumen.serie),
        },
        headers=SIN_CACHE,
    )
