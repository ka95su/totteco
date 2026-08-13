from fastapi import APIRouter, Query

from app.services.log_buffer import log_buffer

router = APIRouter(prefix="/api", tags=["logs"])


@router.get("/logs")
def get_logs(
    tail: int = Query(default=200, ge=1, le=2000),
    level: str | None = Query(default=None),
):
    return {"entries": log_buffer.list_app(tail=tail, level=level)}


@router.get("/downloads/{download_id}/logs")
def get_job_logs(download_id: int):
    entries = log_buffer.list_job(download_id)
    if not entries:
        return {"entries": []}
    return {"entries": entries}
