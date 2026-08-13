from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.download import SettingsResponse, SettingsUpdate
from app.services.settings_service import get_settings_dict, update_settings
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
