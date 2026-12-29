from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.download import DownloadCreate, DownloadResponse, DuplicateCheckResponse, RenameRequest
from app.services.settings_service import create_download, delete_download_file, find_duplicates, get_download, list_downloads, rename_download_file, request_cancel, retry_download
from app.worker.manager import notify_job_deleted, notify_job_updated

router = APIRouter(prefix="/api/downloads", tags=["downloads"])

_NO_STORE_HEADERS = {"Cache-Control": "no-store"}


@router.post("", response_model=DownloadResponse, status_code=201)
async def create_download_endpoint(body: DownloadCreate, db: Session = Depends(get_db)):
    try:
        download = create_download(
            db,
            body.url,
            body.format,
            body.output_path,
            body.format_label,
            body.live_from_start,
            body.wait_for_live,
            body.title,
            body.thumbnail,
            body.release_timestamp,
            body.custom_filename,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    await notify_job_updated(download)
    return download


@router.get("/check-duplicate", response_model=DuplicateCheckResponse)
def check_duplicate_endpoint(url: str = Query(...), db: Session = Depends(get_db)):
    dupes = find_duplicates(db, url)
    return DuplicateCheckResponse(exists=bool(dupes), downloads=dupes)


@router.get("", response_model=list[DownloadResponse])
def list_downloads_endpoint(status: str | None = Query(default=None), db: Session = Depends(get_db)):
    items = list_downloads(db, status)
    payload = [DownloadResponse.model_validate(item).model_dump(mode="json") for item in items]
    return JSONResponse(content=payload, headers=_NO_STORE_HEADERS)


@router.get("/{download_id}", response_model=DownloadResponse)
def get_download_endpoint(download_id: int, db: Session = Depends(get_db)):
    download = get_download(db, download_id)
    if not download:
        raise HTTPException(status_code=404, detail="Download not found")
    return download


@router.delete("/{download_id}", response_model=DownloadResponse)
async def cancel_download_endpoint(download_id: int, db: Session = Depends(get_db)):
    download = get_download(db, download_id)
    if not download:
        raise HTTPException(status_code=404, detail="Download not found")
    download = request_cancel(db, download)
    await notify_job_updated(download)
    return download


@router.post("/{download_id}/retry", response_model=DownloadResponse)
async def retry_download_endpoint(download_id: int, db: Session = Depends(get_db)):
    download = get_download(db, download_id)
    if not download:
        raise HTTPException(status_code=404, detail="Download not found")
    try:
        download = retry_download(db, download)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    await notify_job_updated(download)
    return download


@router.delete("/{download_id}/file", status_code=204)
async def delete_file_endpoint(download_id: int, db: Session = Depends(get_db)):
    download = get_download(db, download_id)
    if not download:
        raise HTTPException(status_code=404, detail="Download not found")
    try:
        delete_download_file(db, download)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    await notify_job_deleted(download_id)


@router.patch("/{download_id}/filename", response_model=DownloadResponse)
async def rename_download_endpoint(download_id: int, body: RenameRequest, db: Session = Depends(get_db)):
    download = get_download(db, download_id)
    if not download:
        raise HTTPException(status_code=404, detail="Download not found")
    try:
        download = rename_download_file(db, download, body.filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    await notify_job_updated(download)
    return download
