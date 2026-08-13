import asyncio
import json
import logging
import time
from datetime import datetime, timezone

from app.db.models import Download, DownloadStatus
from app.db.session import SessionLocal
from app.services.downloader import YtdlpRunner, build_ytdlp_command, fetch_preview, update_download_in_db
from app.services.log_buffer import log_buffer
from app.services.media_probe import probe_media
from app.services.settings_service import get_settings_dict
from app.services.title_utils import is_bad_title, resolve_title, sanitize_thumbnail

MEDIA_DB_KEYS = ("width", "height", "vcodec", "acodec", "fps", "vbr", "abr", "tbr")

logger = logging.getLogger(__name__)


class EventBroadcaster:
    def __init__(self):
        self._subscribers: list[asyncio.Queue] = []

    async def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        if queue in self._subscribers:
            self._subscribers.remove(queue)

    async def publish(self, event_type: str, data: dict) -> None:
        payload = json.dumps({"type": event_type, **data})
        dead: list[asyncio.Queue] = []
        for q in self._subscribers:
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            self.unsubscribe(q)


broadcaster = EventBroadcaster()


def download_to_dict(download: Download) -> dict:
    return {
        "id": download.id,
        "url": download.url,
        "title": download.title,
        "thumbnail": download.thumbnail,
        "status": download.status,
        "progress": download.progress,
        "downloaded_bytes": download.downloaded_bytes,
        "total_bytes": download.total_bytes,
        "speed": download.speed,
        "eta": download.eta,
        "format": download.format,
        "format_label": download.format_label,
        "live_from_start": download.live_from_start,
        "filename": download.filename,
        "filepath": download.filepath,
        "width": download.width,
        "height": download.height,
        "vcodec": download.vcodec,
        "acodec": download.acodec,
        "fps": download.fps,
        "vbr": download.vbr,
        "abr": download.abr,
        "tbr": download.tbr,
        "output_path": download.output_path,
        "error_message": download.error_message,
        "retry_count": download.retry_count,
        "created_at": download.created_at.isoformat() if download.created_at else None,
        "started_at": download.started_at.isoformat() if download.started_at else None,
        "completed_at": download.completed_at.isoformat() if download.completed_at else None,
    }


async def notify_job_updated(download: Download) -> None:
    await broadcaster.publish("job_updated", {"job": download_to_dict(download)})


async def notify_job_deleted(download_id: int) -> None:
    await broadcaster.publish("job_deleted", {"id": download_id})


async def notify_log(entry: dict) -> None:
    await broadcaster.publish("log", {"entry": entry})


class WorkerManager:
    def __init__(self):
        self._semaphore: asyncio.Semaphore | None = None
        self._max_jobs = 2
        self._running_tasks: dict[int, asyncio.Task] = {}
        self._runners: dict[int, YtdlpRunner] = {}
        self._active_count = 0
        self._lock = asyncio.Lock()
        self._stop = False
        self._loop: asyncio.AbstractEventLoop | None = None

    def configure(self, max_jobs: int) -> None:
        if self._semaphore is None or max_jobs != self._max_jobs:
            self._max_jobs = max_jobs
            self._semaphore = asyncio.Semaphore(max_jobs)

    async def run_forever(self) -> None:
        self._loop = asyncio.get_running_loop()
        db = SessionLocal()
        try:
            cfg = get_settings_dict(db)
            self.configure(cfg["max_concurrent_jobs"])
        finally:
            db.close()

        while not self._stop:
            await self._poll_cancel_requests()
            await self._dispatch_jobs()
            await asyncio.sleep(1)

    async def _dispatch_jobs(self) -> None:
        assert self._semaphore is not None
        async with self._lock:
            if self._active_count >= self._max_jobs:
                return

        db = SessionLocal()
        try:
            cfg = get_settings_dict(db)
            self.configure(cfg["max_concurrent_jobs"])

            queued = (
                db.query(Download)
                .filter(
                    Download.status.in_(
                        [DownloadStatus.QUEUED.value, DownloadStatus.RETRYING.value]
                    )
                )
                .order_by(Download.created_at.asc())
                .limit(self._max_jobs)
                .all()
            )

            for job in queued:
                async with self._lock:
                    if self._active_count >= self._max_jobs or job.id in self._running_tasks:
                        continue
                    self._active_count += 1
                task = asyncio.create_task(self._process_job(job.id, cfg["fragment_concurrency"]))
                self._running_tasks[job.id] = task
        finally:
            db.close()

    async def _poll_cancel_requests(self) -> None:
        db = SessionLocal()
        try:
            cancelling = (
                db.query(Download)
                .filter(Download.status == DownloadStatus.CANCEL_REQUESTED.value)
                .all()
            )
            for job in cancelling:
                runner = self._runners.get(job.id)
                if runner:
                    runner.terminate()
                elif job.status == DownloadStatus.CANCEL_REQUESTED.value:
                    job.status = DownloadStatus.CANCELLED.value
                    job.completed_at = datetime.now(timezone.utc)
                    db.commit()
                    await notify_job_updated(job)
        finally:
            db.close()

    async def _process_job(self, job_id: int, fragment_concurrency: int) -> None:
        assert self._semaphore is not None
        try:
            async with self._semaphore:
                db = SessionLocal()
                try:
                    job = db.get(Download, job_id)
                    if not job or job.status not in (
                        DownloadStatus.QUEUED.value,
                        DownloadStatus.RETRYING.value,
                    ):
                        return

                    job.status = DownloadStatus.DOWNLOADING.value
                    job.started_at = datetime.now(timezone.utc)
                    db.commit()
                    db.refresh(job)
                    await notify_job_updated(job)

                    url = job.url
                    fmt = job.format
                    output_path = job.output_path
                    live_from_start = job.live_from_start
                    job_title = job.title
                    job_thumbnail = job.thumbnail
                finally:
                    db.close()

                try:
                    preview = await fetch_preview(url)
                    meta_fields: dict = {}
                    if is_bad_title(job_title) and preview.get("title"):
                        resolved = resolve_title(preview["title"], url=url)
                        if resolved:
                            meta_fields["title"] = resolved
                    if not job_thumbnail and preview.get("thumbnail"):
                        thumb = sanitize_thumbnail(preview["thumbnail"])
                        if thumb:
                            meta_fields["thumbnail"] = thumb
                    if meta_fields:
                        updated = update_download_in_db(job_id, **meta_fields)
                        if updated:
                            await notify_job_updated(updated)
                except Exception:
                    logger.debug("Failed to fetch preview metadata for job %s", job_id)

                loop = self._loop
                last_emit = 0.0
                pending_progress = None

                def emit_progress(update):
                    nonlocal last_emit
                    fields = {
                        "progress": update.progress,
                        "downloaded_bytes": update.downloaded_bytes,
                        "total_bytes": update.total_bytes,
                        "speed": update.speed,
                        "eta": update.eta,
                    }
                    if update.progress >= 100:
                        fields["status"] = DownloadStatus.MERGING.value
                    if update.filename:
                        fields["filename"] = update.filename
                    updated = update_download_in_db(job_id, **fields)
                    if updated and loop:
                        asyncio.run_coroutine_threadsafe(notify_job_updated(updated), loop)
                    last_emit = time.monotonic()

                def on_progress(update):
                    nonlocal pending_progress
                    pending_progress = update
                    if time.monotonic() - last_emit >= 0.5:
                        emit_progress(update)
                        pending_progress = None

                def on_log_line(line: str) -> None:
                    log_buffer.append_job(job_id, line)

                def on_media_meta(fields: dict) -> None:
                    db_fields = {k: fields[k] for k in MEDIA_DB_KEYS if k in fields}
                    if not db_fields:
                        return
                    updated = update_download_in_db(job_id, **db_fields)
                    if updated and loop:
                        asyncio.run_coroutine_threadsafe(notify_job_updated(updated), loop)

                runner = YtdlpRunner(
                    on_progress=on_progress,
                    on_log_line=on_log_line,
                    on_media_meta=on_media_meta,
                    job_id=job_id,
                )
                self._runners[job_id] = runner
                cmd = build_ytdlp_command(url, output_path, fmt, fragment_concurrency, live_from_start)
                log_buffer.append_app("INFO", "worker", f"Job {job_id} started: {url}")

                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, runner.start, cmd)
                code, output = await loop.run_in_executor(None, runner.wait_and_collect)

                if pending_progress:
                    emit_progress(pending_progress)

                db = SessionLocal()
                try:
                    job = db.get(Download, job_id)
                    if not job:
                        return

                    if job.status == DownloadStatus.CANCEL_REQUESTED.value or runner._cancelled:
                        job.status = DownloadStatus.CANCELLED.value
                        job.completed_at = datetime.now(timezone.utc)
                    elif code == 0:
                        job.status = DownloadStatus.COMPLETED.value
                        job.progress = 100.0
                        job.completed_at = datetime.now(timezone.utc)
                        if runner.filepath:
                            from pathlib import Path

                            job.filepath = runner.filepath
                            job.filename = Path(runner.filepath).name

                        new_title = runner.title if not is_bad_title(runner.title) else None
                        resolved = resolve_title(
                            new_title or job.title,
                            filepath=runner.filepath,
                            filename=job.filename,
                            url=job.url,
                        )
                        if resolved:
                            job.title = resolved

                        if runner.thumbnail:
                            thumb = sanitize_thumbnail(runner.thumbnail)
                            if thumb:
                                job.thumbnail = thumb

                        media = runner.media_fields()
                        for key in MEDIA_DB_KEYS:
                            if key in media:
                                setattr(job, key, media[key])
                        if media.get("filesize") and not job.total_bytes:
                            job.total_bytes = media["filesize"]

                        needs_probe = job.filepath and (
                            job.height is None or job.vcodec is None
                        )
                        if needs_probe:
                            probed = probe_media(job.filepath)
                            for key in MEDIA_DB_KEYS:
                                if getattr(job, key) is None and key in probed:
                                    setattr(job, key, probed[key])
                            if not job.total_bytes and probed.get("filesize"):
                                job.total_bytes = probed["filesize"]
                    else:
                        job.status = DownloadStatus.FAILED.value
                        job.error_message = output[-500:] if output else f"yt-dlp exited with code {code}"
                        job.completed_at = datetime.now(timezone.utc)

                    db.commit()
                    db.refresh(job)
                    if job.status == DownloadStatus.COMPLETED.value:
                        log_buffer.append_app("INFO", "worker", f"Job {job_id} completed")
                    elif job.status == DownloadStatus.FAILED.value:
                        log_buffer.append_app(
                            "ERROR",
                            "worker",
                            f"Job {job_id} failed: {job.error_message or 'unknown error'}",
                        )
                    elif job.status == DownloadStatus.CANCELLED.value:
                        log_buffer.append_app("INFO", "worker", f"Job {job_id} cancelled")
                    await notify_job_updated(job)
                finally:
                    db.close()
        except Exception as e:
            logger.exception("Job %s failed", job_id)
            log_buffer.append_app("ERROR", "worker", f"Job {job_id} exception: {e}")
            updated = update_download_in_db(
                job_id,
                status=DownloadStatus.FAILED.value,
                error_message=str(e),
                completed_at=datetime.now(timezone.utc),
            )
            if updated:
                await notify_job_updated(updated)
        finally:
            self._runners.pop(job_id, None)
            self._running_tasks.pop(job_id, None)
            async with self._lock:
                self._active_count = max(0, self._active_count - 1)

    def stop(self) -> None:
        self._stop = True
        for runner in self._runners.values():
            runner.terminate()


worker_manager = WorkerManager()
