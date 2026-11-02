from fastapi import FastAPI

from app.routers import salud

app = FastAPI(title="Fidelización")
app.include_router(salud.router)
