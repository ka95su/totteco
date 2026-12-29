from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.download import SettingsResponse, SettingsUpdate
from app.services.cookies_service import (
    delete_cookies,
    delete_youtube_cookies,
    save_cookies,
    save_youtube_cookies,
)
from app.services.settings_service import get_settings_dict, update_settings
from app.services.ytdlp_updater import get_ytdlp_version, update_ytdlp
from app.worker.manager import worker_manager

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=SettingsResponse)
def get_settings_endpoint(db: Session = Depends(get_db)):
    return get_settings_dict(db)


@router.put("", response_model=SettingsResponse)
def update_settings_endpoint(body: SettingsUpdate, db: Session = Depends(get_db)):
    updates = body.model_dump(exclude_none=True)
    try:
        result = update_settings(db, updates)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    if "max_concurrent_jobs" in updates:
        worker_manager.configure(result["max_concurrent_jobs"])

    return result


@router.post("/youtube-cookies", response_model=SettingsResponse)
async def upload_youtube_cookies(file: UploadFile = File(...), db: Session = Depends(get_db)):
    raw = await file.read()
    try:
        save_youtube_cookies(raw)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return get_settings_dict(db)


@router.delete("/youtube-cookies", response_model=SettingsResponse)
def delete_youtube_cookies_endpoint(db: Session = Depends(get_db)):
    delete_youtube_cookies()
    return get_settings_dict(db)


@router.post("/bilibili-cookies", response_model=SettingsResponse)
async def upload_bilibili_cookies(file: UploadFile = File(...), db: Session = Depends(get_db)):
    raw = await file.read()
    try:
        save_cookies("bilibili", raw)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return get_settings_dict(db)


@router.delete("/bilibili-cookies", response_model=SettingsResponse)
def delete_bilibili_cookies_endpoint(db: Session = Depends(get_db)):
    delete_cookies("bilibili")
    return get_settings_dict(db)


@router.get("/ytdlp")
def get_ytdlp_endpoint():
    return {"version": get_ytdlp_version(), "active_jobs": worker_manager.has_active_jobs}


@router.post("/ytdlp/update")
async def update_ytdlp_endpoint():
    if worker_manager.has_active_jobs:
        raise HTTPException(
            status_code=409,
            detail="ダウンロード実行中はyt-dlpを更新できません。完了後に試してください",
        )
    import asyncio

    try:
        return await asyncio.to_thread(update_ytdlp)
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
