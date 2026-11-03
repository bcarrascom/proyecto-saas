from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.plantillas import DIR_ASSETS_NEGOCIOS, DIR_STATIC
from app.routers import publico, salud

app = FastAPI(title="Fidelización")
app.mount("/static", StaticFiles(directory=DIR_STATIC), name="static")
# Logos por negocio (assets/negocios/{slug}/logo.png). La carpeta puede no existir aún.
app.mount(
    "/assets/negocios",
    StaticFiles(directory=DIR_ASSETS_NEGOCIOS, check_dir=False),
    name="assets_negocios",
)
app.include_router(salud.router)
app.include_router(publico.router)
