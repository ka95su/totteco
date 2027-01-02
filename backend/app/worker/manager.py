import asyncio
import json
import logging
import time
from datetime import datetime, timedelta, timezone

from app.db.models import Download, DownloadStatus
from app.db.session import SessionLocal
from app.services.downloader import (
    YtdlpRunner,
    auto_retry_delay_minutes,
    build_ytdlp_command,
    fetch_preview,
    is_retryable_network_error,
    is_upcoming_availability_error,
    update_download_in_db,
)
from app.services.log_buffer import log_buffer
from app.services.media_probe import probe_media
from app.services.settings_service import get_settings_dict
from app.services.title_utils import is_bad_title, resolve_title, sanitize_thumbnail

MEDIA_DB_KEYS = ("width", "height", "vcodec", "acodec", "fps", "vbr", "abr", "tbr")
WAIT_POLL_INTERVAL_SEC = 30
WAIT_MAX_HOURS = 24
WAIT_RELEASE_LEAD_SEC = 120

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


def _iso_utc(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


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
        "wait_for_live": download.wait_for_live,
        "release_timestamp": download.release_timestamp,
        "filename": download.filename,
        "custom_filename": download.custom_filename,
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
        "auto_retry_count": download.auto_retry_count or 0,
        "auto_retry_max": download.auto_retry_max if download.auto_retry_max is not None else 5,
        "next_retry_at": _iso_utc(download.next_retry_at),
        "created_at": _iso_utc(download.created_at),
        "started_at": _iso_utc(download.started_at),
        "completed_at": _iso_utc(download.completed_at),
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
        self._wait_last_check: dict[int, float] = {}
        self._wait_release_ts: dict[int, int] = {}

    @property
    def has_active_jobs(self) -> bool:
        return self._active_count > 0 or bool(self._running_tasks)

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
            await self._poll_waiting_jobs()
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

            now = datetime.now(timezone.utc)
            queued = (
                db.query(Download)
                .filter(
                    Download.status.in_(
                        [DownloadStatus.QUEUED.value, DownloadStatus.RETRYING.value]
                    )
                    | (
                        (Download.status == DownloadStatus.RETRY_WAIT.value)
                        & (
                            Download.next_retry_at.is_(None)
                            | (Download.next_retry_at <= now)
                        )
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
                    job.next_retry_at = None
                    job.completed_at = datetime.now(timezone.utc)
                    db.commit()
                    await notify_job_updated(job)
                    self._wait_last_check.pop(job.id, None)
                    self._wait_release_ts.pop(job.id, None)
        finally:
            db.close()

    async def _poll_waiting_jobs(self) -> None:
        """Advance WAITING premiere/live reservations without consuming download slots."""
        db = SessionLocal()
        try:
            waiting_rows = (
                db.query(Download.id, Download.url, Download.created_at)
                .filter(
                    Download.status == DownloadStatus.WAITING.value,
                    Download.wait_for_live.is_(True),
                )
                .order_by(Download.created_at.asc())
                .all()
            )
            waiting = [(row.id, row.url, row.created_at) for row in waiting_rows]
        finally:
            db.close()

        now_mono = time.monotonic()
        now_utc = datetime.now(timezone.utc)
        now_epoch = int(now_utc.timestamp())

        for job_id, url, created_at in waiting:
            last = self._wait_last_check.get(job_id, 0.0)
            if now_mono - last < WAIT_POLL_INTERVAL_SEC:
                continue
            self._wait_last_check[job_id] = now_mono

            created = created_at
            if created is not None:
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                age = now_utc - created
                if age.total_seconds() > WAIT_MAX_HOURS * 3600:
                    updated = update_download_in_db(
                        job_id,
                        status=DownloadStatus.FAILED.value,
                        error_message=f"Wait timed out after {WAIT_MAX_HOURS} hours",
                        completed_at=now_utc,
                    )
                    if updated:
                        log_buffer.append_app(
                            "WARNING",
                            "worker",
                            f"Job {job_id} wait-for-live timed out",
                        )
                        await notify_job_updated(updated)
                    self._wait_last_check.pop(job_id, None)
                    self._wait_release_ts.pop(job_id, None)
                    continue

            cached_release = self._wait_release_ts.get(job_id)
            if cached_release and now_epoch < cached_release - WAIT_RELEASE_LEAD_SEC:
                continue

            try:
                preview = await fetch_preview(url)
            except Exception as exc:
                logger.debug("Wait poll preview failed for job %s: %s", job_id, exc)
                continue

            release_ts = preview.get("release_timestamp")
            if isinstance(release_ts, int) and release_ts > 0:
                self._wait_release_ts[job_id] = release_ts

            # Re-check status — may have been cancelled while previewing.
            db = SessionLocal()
            try:
                current = db.get(Download, job_id)
                if not current or current.status != DownloadStatus.WAITING.value:
                    self._wait_last_check.pop(job_id, None)
                    self._wait_release_ts.pop(job_id, None)
                    continue

                live_status = preview.get("live_status")
                is_live = bool(preview.get("is_live")) or live_status == "is_live"
                still_upcoming = live_status == "is_upcoming"
                # Premiere VOD / ended live archive / live now — anything not upcoming.
                available = is_live or not still_upcoming

                meta_fields: dict = {}
                if preview.get("title") and (
                    is_bad_title(current.title) or not current.title
                ):
                    resolved = resolve_title(preview["title"], url=current.url)
                    if resolved:
                        meta_fields["title"] = resolved
                if preview.get("thumbnail") and not current.thumbnail:
                    thumb = sanitize_thumbnail(preview["thumbnail"])
                    if thumb:
                        meta_fields["thumbnail"] = thumb
                if (
                    isinstance(release_ts, int)
                    and release_ts > 0
                    and current.release_timestamp != release_ts
                ):
                    meta_fields["release_timestamp"] = release_ts

                far_from_release = (
                    isinstance(release_ts, int)
                    and release_ts > 0
                    and now_epoch < release_ts - WAIT_RELEASE_LEAD_SEC
                )

                if still_upcoming or far_from_release:
                    if meta_fields:
                        for key, value in meta_fields.items():
                            setattr(current, key, value)
                        db.commit()
                        db.refresh(current)
                        await notify_job_updated(current)
                elif available:
                    for key, value in meta_fields.items():
                        setattr(current, key, value)
                    current.status = DownloadStatus.QUEUED.value
                    current.error_message = None
                    db.commit()
                    db.refresh(current)
                    log_buffer.append_app(
                        "INFO",
                        "worker",
                        f"Job {job_id} available — queued for download",
                    )
                    await notify_job_updated(current)
                    self._wait_last_check.pop(job_id, None)
                    self._wait_release_ts.pop(job_id, None)
            finally:
                db.close()

    def _fail_or_schedule_retry(self, db, job: Download, output: str | None, code: int | None = None) -> None:
        """Mark FAILED, or schedule a finite auto-retry for network errors.

        Mutates `job` in the caller's session; caller commits.
        """
        cfg = get_settings_dict(db)
        max_retries = cfg["auto_retry_max"] if cfg["auto_retry_enabled"] else 0
        job.auto_retry_max = cfg["auto_retry_max"]
        error_text = output[-500:] if output else f"yt-dlp exited with code {code}"
        if (
            max_retries > 0
            and (job.auto_retry_count or 0) < max_retries
            and is_retryable_network_error(output)
        ):
            delay = auto_retry_delay_minutes(job.auto_retry_count or 0)
            job.auto_retry_count = (job.auto_retry_count or 0) + 1
            job.status = DownloadStatus.RETRY_WAIT.value
            job.next_retry_at = datetime.now(timezone.utc) + timedelta(minutes=delay)
            job.error_message = error_text
            job.completed_at = None
            job.speed = 0.0
            job.eta = None
            log_buffer.append_app(
                "WARNING",
                "worker",
                f"Job {job.id} network error — auto-retry "
                f"{job.auto_retry_count}/{max_retries} in {delay} min",
            )
        else:
            job.status = DownloadStatus.FAILED.value
            job.next_retry_at = None
            job.error_message = error_text
            job.completed_at = datetime.now(timezone.utc)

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
                        DownloadStatus.RETRY_WAIT.value,
                    ):
                        return

                    job.status = DownloadStatus.DOWNLOADING.value
                    job.next_retry_at = None
                    job.speed = 0.0
                    job.eta = None
                    job.started_at = datetime.now(timezone.utc)
                    db.commit()
                    db.refresh(job)
                    await notify_job_updated(job)

                    url = job.url
                    fmt = job.format
                    output_path = job.output_path
                    live_from_start = job.live_from_start
                    custom_filename = job.custom_filename
                    wait_for_live = job.wait_for_live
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
                cmd = build_ytdlp_command(
                    url,
                    output_path,
                    fmt,
                    fragment_concurrency,
                    live_from_start,
                    wait_for_live,
                    custom_filename,
                )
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
                        job.next_retry_at = None
                        job.completed_at = datetime.now(timezone.utc)
                    elif code == 0:
                        job.status = DownloadStatus.COMPLETED.value
                        job.progress = 100.0
                        job.error_message = None
                        job.auto_retry_count = 0
                        job.next_retry_at = None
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
                    elif is_upcoming_availability_error(output):
                        job.wait_for_live = True
                        job.status = DownloadStatus.WAITING.value
                        job.completed_at = None
                        job.error_message = None
                        job.progress = 0.0
                        job.speed = 0.0
                        job.eta = None
                        try:
                            preview = await fetch_preview(job.url)
                            if preview.get("title") and (
                                is_bad_title(job.title) or not job.title
                            ):
                                resolved = resolve_title(preview["title"], url=job.url)
                                if resolved:
                                    job.title = resolved
                            if preview.get("thumbnail") and not job.thumbnail:
                                thumb = sanitize_thumbnail(preview["thumbnail"])
                                if thumb:
                                    job.thumbnail = thumb
                            rts = preview.get("release_timestamp")
                            if isinstance(rts, int) and rts > 0:
                                job.release_timestamp = rts
                                self._wait_release_ts[job_id] = rts
                        except Exception:
                            logger.debug(
                                "Failed to enrich metadata after wait promote for job %s",
                                job_id,
                            )
                    else:
                        self._fail_or_schedule_retry(db, job, output, code)

                    db.commit()
                    db.refresh(job)
                    if job.status == DownloadStatus.COMPLETED.value:
                        log_buffer.append_app("INFO", "worker", f"Job {job_id} completed")
                    elif job.status == DownloadStatus.WAITING.value:
                        log_buffer.append_app(
                            "INFO",
                            "worker",
                            f"Job {job_id} waiting for premiere/live start",
                        )
                    elif job.status == DownloadStatus.FAILED.value:
                        log_buffer.append_app(
                            "ERROR",
                            "worker",
                            f"Job {job_id} failed: {job.error_message or 'unknown error'}",
                        )
                    elif job.status == DownloadStatus.RETRY_WAIT.value:
                        log_buffer.append_app(
                            "WARNING",
                            "worker",
                            f"Job {job_id} waiting for auto-retry "
                            f"({job.auto_retry_count}/{job.auto_retry_max})",
                        )
                    elif job.status == DownloadStatus.CANCELLED.value:
                        log_buffer.append_app("INFO", "worker", f"Job {job_id} cancelled")
                    await notify_job_updated(job)
                finally:
                    db.close()
        except Exception as e:
            logger.exception("Job %s failed", job_id)
            log_buffer.append_app("ERROR", "worker", f"Job {job_id} exception: {e}")
            db = SessionLocal()
            try:
                job = db.get(Download, job_id)
                if job and job.status not in (
                    DownloadStatus.CANCELLED.value,
                    DownloadStatus.CANCEL_REQUESTED.value,
                    DownloadStatus.COMPLETED.value,
                ):
                    self._fail_or_schedule_retry(db, job, str(e))
                    db.commit()
                    db.refresh(job)
                    await notify_job_updated(job)
            finally:
                db.close()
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
