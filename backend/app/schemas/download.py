from datetime import datetime

from pydantic import BaseModel, Field, field_serializer


class DownloadCreate(BaseModel):
    url: str = Field(..., min_length=1)
    format: str = Field(default="bv*[height<=1080]+ba/b")
    format_label: str | None = None
    live_from_start: bool = False
    wait_for_live: bool = False
    output_path: str | None = None
    title: str | None = None
    thumbnail: str | None = None
    release_timestamp: int | None = None
    custom_filename: str | None = None


class DownloadResponse(BaseModel):
    id: int
    url: str
    title: str | None
    thumbnail: str | None
    status: str
    progress: float
    downloaded_bytes: int
    total_bytes: int | None
    speed: float
    eta: int | None
    format: str
    format_label: str | None
    live_from_start: bool
    wait_for_live: bool = False
    release_timestamp: int | None = None
    filename: str | None
    filepath: str | None
    custom_filename: str | None = None
    width: int | None = None
    height: int | None = None
    vcodec: str | None = None
    acodec: str | None = None
    fps: float | None = None
    vbr: float | None = None
    abr: float | None = None
    tbr: float | None = None
    output_path: str
    error_message: str | None
    retry_count: int
    auto_retry_count: int = 0
    auto_retry_max: int = 5
    next_retry_at: datetime | None = None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None

    model_config = {"from_attributes": True}

    @field_serializer("next_retry_at", "created_at", "started_at", "completed_at")
    def _serialize_utc(self, value: datetime | None) -> str | None:
        if value is None:
            return None
        if value.tzinfo is None:
            from datetime import timezone

            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()


class RenameRequest(BaseModel):
    filename: str = Field(..., min_length=1)


class DuplicateCheckResponse(BaseModel):
    exists: bool
    downloads: list[DownloadResponse]


class MetadataRequest(BaseModel):
    url: str = Field(..., min_length=1)


class MetadataResponse(BaseModel):
    title: str | None
    thumbnail: str | None
    duration: int | None = None


class FormatOption(BaseModel):
    format_id: str
    label: str
    ytdlp_format: str
    category: str


class PreviewRequest(BaseModel):
    url: str = Field(..., min_length=1)


class PreviewResponse(BaseModel):
    title: str | None
    thumbnail: str | None
    duration: int | None = None
    is_live: bool = False
    live_status: str | None = None
    release_timestamp: int | None = None
    presets: list[FormatOption]
    formats: list[FormatOption]


class SettingsResponse(BaseModel):
    max_concurrent_jobs: int
    fragment_concurrency: int
    auto_retry_enabled: bool = True
    auto_retry_max: int = 5
    default_output_path: str
    allowed_output_paths: list[str]
    youtube_cookies_uploaded: bool = False
    youtube_cookies_updated_at: str | None = None
    bilibili_cookies_uploaded: bool = False
    bilibili_cookies_updated_at: str | None = None


class SettingsUpdate(BaseModel):
    max_concurrent_jobs: int | None = Field(default=None, ge=1, le=10)
    fragment_concurrency: int | None = Field(default=None, ge=1, le=16)
    auto_retry_enabled: bool | None = None
    auto_retry_max: int | None = Field(default=None, ge=0, le=20)
    default_output_path: str | None = None
