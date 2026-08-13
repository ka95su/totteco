from fastapi import APIRouter, HTTPException

from app.schemas.download import MetadataRequest, MetadataResponse
from app.services.downloader import fetch_preview

router = APIRouter(prefix="/api", tags=["metadata"])


@router.post("/metadata", response_model=MetadataResponse)
async def metadata_endpoint(body: MetadataRequest):
    try:
        data = await fetch_preview(body.url)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return MetadataResponse(
        title=data["title"],
        thumbnail=data["thumbnail"],
        duration=data["duration"],
    )
