import logging
import threading
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Callable

APP_LOG_MAX = 3000
JOB_LOG_MAX = 500
JOB_LOG_MAX_JOBS = 100


@dataclass
class LogEntry:
    ts: str
    level: str
    source: str
    message: str
    job_id: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class LogBuffer:
    def __init__(self) -> None:
        self._app: deque[LogEntry] = deque(maxlen=APP_LOG_MAX)
        self._jobs: dict[int, deque[LogEntry]] = {}
        self._lock = threading.Lock()
        self._on_app_log: Callable[[LogEntry], None] | None = None

    def set_on_app_log(self, callback: Callable[[LogEntry], None] | None) -> None:
        self._on_app_log = callback

    def append_app(
        self,
        level: str,
        source: str,
        message: str,
        job_id: int | None = None,
    ) -> LogEntry:
        entry = LogEntry(
            ts=datetime.now(timezone.utc).isoformat(),
            level=level.upper(),
            source=source,
            message=message,
            job_id=job_id,
        )
        with self._lock:
            self._app.append(entry)
        if self._on_app_log:
            self._on_app_log(entry)
        return entry

    def append_job(self, job_id: int, line: str) -> LogEntry:
        entry = LogEntry(
            ts=datetime.now(timezone.utc).isoformat(),
            level="INFO",
            source="yt-dlp",
            message=line,
            job_id=job_id,
        )
        with self._lock:
            if job_id not in self._jobs:
                if len(self._jobs) >= JOB_LOG_MAX_JOBS:
                    oldest = next(iter(self._jobs))
                    del self._jobs[oldest]
                self._jobs[job_id] = deque(maxlen=JOB_LOG_MAX)
            self._jobs[job_id].append(entry)
        self.append_app("INFO", f"job:{job_id}", line, job_id=job_id)
        return entry

    def list_app(self, tail: int = 200, level: str | None = None) -> list[dict]:
        with self._lock:
            entries = list(self._app)
        if level and level.upper() != "ALL":
            level_upper = level.upper()
            entries = [e for e in entries if e.level == level_upper]
        return [e.to_dict() for e in entries[-tail:]]

    def list_job(self, job_id: int) -> list[dict]:
        with self._lock:
            job_entries = self._jobs.get(job_id)
            if not job_entries:
                return []
            entries = list(job_entries)
        return [e.to_dict() for e in entries]


class RingBufferHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = self.format(record)
            log_buffer.append_app(record.levelname, record.name, message)
        except Exception:
            self.handleError(record)


log_buffer = LogBuffer()
