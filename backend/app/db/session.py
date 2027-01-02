from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.db.models import Base

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def migrate_db() -> None:
    inspector = inspect(engine)
    if not inspector.has_table("downloads"):
        return

    columns = {col["name"] for col in inspector.get_columns("downloads")}
    alterations = {
        "format_label": "ALTER TABLE downloads ADD COLUMN format_label TEXT",
        "live_from_start": "ALTER TABLE downloads ADD COLUMN live_from_start BOOLEAN DEFAULT 0",
        "wait_for_live": "ALTER TABLE downloads ADD COLUMN wait_for_live BOOLEAN DEFAULT 0",
        "release_timestamp": "ALTER TABLE downloads ADD COLUMN release_timestamp INTEGER",
        "filepath": "ALTER TABLE downloads ADD COLUMN filepath TEXT",
        "custom_filename": "ALTER TABLE downloads ADD COLUMN custom_filename TEXT",
        "width": "ALTER TABLE downloads ADD COLUMN width INTEGER",
        "height": "ALTER TABLE downloads ADD COLUMN height INTEGER",
        "vcodec": "ALTER TABLE downloads ADD COLUMN vcodec VARCHAR(64)",
        "acodec": "ALTER TABLE downloads ADD COLUMN acodec VARCHAR(64)",
        "fps": "ALTER TABLE downloads ADD COLUMN fps FLOAT",
        "vbr": "ALTER TABLE downloads ADD COLUMN vbr FLOAT",
        "abr": "ALTER TABLE downloads ADD COLUMN abr FLOAT",
        "tbr": "ALTER TABLE downloads ADD COLUMN tbr FLOAT",
        "auto_retry_count": "ALTER TABLE downloads ADD COLUMN auto_retry_count INTEGER DEFAULT 0",
        "auto_retry_max": "ALTER TABLE downloads ADD COLUMN auto_retry_max INTEGER DEFAULT 5",
        "next_retry_at": "ALTER TABLE downloads ADD COLUMN next_retry_at DATETIME",
    }
    with engine.begin() as conn:
        for name, sql in alterations.items():
            if name not in columns:
                conn.execute(text(sql))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    migrate_db()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
