from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.db import init_db, migrate_db, seed_capacity
from app.views import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    migrate_db()
    seed_capacity()
    yield


app = FastAPI(title="RTS Tracker", lifespan=lifespan)

app.include_router(router)

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def index():
    return FileResponse("static/index.html")
