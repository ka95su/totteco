import asyncio
import logging
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import downloads, events, logs, media, metadata, preview
from app.api import settings as settings_api
from app.config import settings as app_settings
from app.db.session import SessionLocal, init_db
from app.services.log_buffer import RingBufferHandler, log_buffer
from app.services.settings_service import init_settings, reset_interrupted_downloads
from app.services.ytdlp_updater import update_ytdlp_on_startup
from app.worker.manager import notify_log, worker_manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ring_handler = RingBufferHandler()
ring_handler.setFormatter(logging.Formatter("%(message)s"))
logging.getLogger().addHandler(ring_handler)


@asynccontextmanager
async def lifespan(app: FastAPI):
    loop = asyncio.get_running_loop()

    def on_app_log(entry) -> None:
        asyncio.run_coroutine_threadsafe(notify_log(entry.to_dict()), loop)

    log_buffer.set_on_app_log(on_app_log)

    init_db()
    for path in app_settings.allowed_paths_list:
        Path(path).mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        init_settings(db)
        reset_interrupted_downloads(db)
    finally:
        db.close()

    worker_task = asyncio.create_task(worker_manager.run_forever())
    update_task = asyncio.create_task(update_ytdlp_on_startup())
    logger.info("Worker manager started")
    yield
    update_task.cancel()
    worker_manager.stop()
    worker_task.cancel()
    for task in (update_task, worker_task):
        try:
            await task
        except asyncio.CancelledError:
            pass
    logger.info("Worker manager stopped")


app = FastAPI(title="Totteco", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(downloads.router)
app.include_router(media.router)
app.include_router(settings_api.router)
app.include_router(metadata.router)
app.include_router(preview.router)
app.include_router(logs.router)
app.include_router(events.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
