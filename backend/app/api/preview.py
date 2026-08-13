from fastapi import APIRouter, HTTPException

from app.schemas.download import PreviewRequest, PreviewResponse
from app.services.downloader import fetch_preview

router = APIRouter(prefix="/api", tags=["preview"])


@router.post("/preview", response_model=PreviewResponse)
async def preview_endpoint(body: PreviewRequest):
    try:
        data = await fetch_preview(body.url)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return PreviewResponse(**data)
