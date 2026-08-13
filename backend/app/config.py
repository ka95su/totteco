from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:////data/jobs.db"
    downloads_dir: str = "/downloads"
    max_concurrent_jobs: int = 2
    fragment_concurrency: int = 1
    allowed_output_paths: str = "/downloads,/downloads/music,/downloads/videos"
    default_output_path: str = "/downloads"
    ytdlp_update_on_start: bool = True

    @property
    def allowed_paths_list(self) -> list[str]:
        return [p.strip() for p in self.allowed_output_paths.split(",") if p.strip()]


settings = Settings()
