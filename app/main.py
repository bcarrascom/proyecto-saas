from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.auth import CsrfInvalido, NoAutenticado, SinPermiso
from app.config import settings
from app.plantillas import DIR_ASSETS_NEGOCIOS, DIR_STATIC, SIN_CACHE, templates
from app.routers import metricas, panel, publico, raiz, salud, servicios

app = FastAPI(title="Fidelización")

# Sesión del panel en una cookie firmada (HttpOnly siempre). Los 7 días son solo un tope:
# el vencimiento real es el corte de los lunes (ver app/auth.py).
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.clave_sesion,
    session_cookie="sesion",
    max_age=7 * 24 * 60 * 60,
    same_site="lax",
    https_only=settings.es_produccion,
)

app.mount("/static", StaticFiles(directory=DIR_STATIC), name="static")
# Logos por negocio (assets/negocios/{slug}/logo.png). La carpeta puede no existir aún.
app.mount(
    "/assets/negocios",
    StaticFiles(directory=DIR_ASSETS_NEGOCIOS, check_dir=False),
    name="assets_negocios",
)
app.include_router(raiz.router)
app.include_router(salud.router)
app.include_router(publico.router)
app.include_router(panel.router)
app.include_router(metricas.router)
app.include_router(servicios.router)


@app.exception_handler(NoAutenticado)
def _a_login(request: Request, exc: NoAutenticado):
    return RedirectResponse("/panel/login", status_code=303)


@app.exception_handler(SinPermiso)
def _a_escaner(request: Request, exc: SinPermiso):
    # Sin mensaje de error: al empleado no le sirve saber que existe otra sección.
    return RedirectResponse("/panel", status_code=303)


@app.exception_handler(CsrfInvalido)
def _csrf_invalido(request: Request, exc: CsrfInvalido):
    # Caso típico legítimo: una pestaña abierta desde antes de iniciar o cerrar sesión.
    return templates.TemplateResponse(
        request, "panel/expirado.html", status_code=403, headers=SIN_CACHE
    )
