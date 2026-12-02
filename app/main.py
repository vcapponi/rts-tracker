from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.db import init_db, migrate_db
from app.views import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    migrate_db()
    yield


app = FastAPI(title="RTS Tracker", lifespan=lifespan)



@app.middleware("http")
async def revalidate_cached_files(request, call_next):
    """Make browsers check for a newer version, so an old page never runs against a new API."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


app.include_router(router)

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def index():
    return FileResponse("static/index.html")
