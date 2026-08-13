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
    with engine.begin() as conn:
        if "format_label" not in columns:
            conn.execute(text("ALTER TABLE downloads ADD COLUMN format_label TEXT"))
        if "live_from_start" not in columns:
            conn.execute(text("ALTER TABLE downloads ADD COLUMN live_from_start BOOLEAN DEFAULT 0"))
        if "filepath" not in columns:
            conn.execute(text("ALTER TABLE downloads ADD COLUMN filepath TEXT"))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    migrate_db()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
