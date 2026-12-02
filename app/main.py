import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.db import backup_daily, init_db, migrate_db
from app.views import router


logger = logging.getLogger("uvicorn.error")
STATIC_DIR = Path(__file__).parent.parent / "static"


def _try_daily_backup():
    try:
        backup_daily()
    except Exception:  # a failed backup must not stop the app, or the loop
        logger.exception("Daily backup failed")


async def _backup_loop():
    while True:
        await asyncio.sleep(3600)
        await asyncio.to_thread(_try_daily_backup)


@asynccontextmanager
async def lifespan(app: FastAPI):
    _try_daily_backup()  # before any migration touches the data
    init_db()
    migrate_db()
    task = asyncio.create_task(_backup_loop())
    yield
    task.cancel()


app = FastAPI(title="RTS Tracker", lifespan=lifespan)


@app.middleware("http")
async def block_other_websites(request, call_next):
    """There is no login, so stop other websites from changing data through the browser."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
        if urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "Request from another website blocked"}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def revalidate_cached_files(request, call_next):
    """Make browsers check for a newer version, so an old page never runs against a new API."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


app.include_router(router)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(
        STATIC_DIR / "index.html",
        headers={"Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'"},
    )
