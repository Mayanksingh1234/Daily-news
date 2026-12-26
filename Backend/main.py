import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.database import supabase
from app.routes.briefings import router as briefings_router
from app.routes.episodes import router as episodes_router
from app.services.job_worker import run_episode_worker
from app.services.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


def _enabled(name: str, default: bool = True) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = asyncio.Event()
    worker_task = None

    if _enabled("ENABLE_SCHEDULER", True):
        start_scheduler()
    if _enabled("ENABLE_EPISODE_WORKER", True):
        worker_task = asyncio.create_task(run_episode_worker(stop_event))

    app.state.worker_task = worker_task
    app.state.worker_stop_event = stop_event
    try:
        yield
    finally:
        stop_event.set()
        if worker_task:
            await worker_task
        stop_scheduler()


app = FastAPI(
    title="Scheduled Research-to-Podcast Agent",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,https://daily-news-1-xute.onrender.com",
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(briefings_router)
app.include_router(episodes_router)


@app.get("/")
def health_check():
    return {"status": "ok", "message": "Scheduled Podcast Agent API", "version": "2.0.0"}


@app.get("/health/ready")
def readiness_check():
    try:
        supabase.table("briefings").select("id").limit(1).execute()
        return {"status": "ready", "database": "connected"}
    except Exception as error:
        logger.exception("Readiness check failed")
        raise HTTPException(status_code=503, detail="Database unavailable") from error
