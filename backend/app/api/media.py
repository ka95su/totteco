from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.media_service import (
    MediaForbiddenError,
    MediaNotFoundError,
    guess_media_type,
    resolve_media_path,
)
from app.services.settings_service import get_download

router = APIRouter(prefix="/api/downloads", tags=["media"])


@router.get("/{download_id}/media")
def stream_media(download_id: int, db: Session = Depends(get_db)):
    download = get_download(db, download_id)
    if not download:
        raise HTTPException(status_code=404, detail="Download not found")

    try:
        path = resolve_media_path(download)
    except MediaForbiddenError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except MediaNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    media_type = guess_media_type(path)
    return FileResponse(
        path,
        media_type=media_type,
        filename=path.name,
    )
