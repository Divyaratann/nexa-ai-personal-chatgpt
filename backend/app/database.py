from datetime import datetime, timezone
from typing import Generator
import json
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from app.config import settings


def ensure_directories() -> None:
    settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    settings.GENERATED_DIR.mkdir(parents=True, exist_ok=True)


ensure_directories()

db_url = settings.normalized_database_url
is_sqlite = db_url.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}

engine = create_engine(
    db_url,
    connect_args=connect_args,
    pool_pre_ping=True,
)

if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


DEFAULT_SYSTEM_SETTINGS = {
    "allow_registration": (True, False),
    "rate_limit_per_minute": (settings.RATE_LIMIT_PER_MINUTE, False),
    "max_upload_mb": (settings.MAX_UPLOAD_MB, False),
    "sandbox_enabled": (True, False),
    "web_search_enabled": (True, False),
    "default_model": ("gemini-3.5-flash-lite" if settings.GEMINI_API_KEY else "nexa-demo-pro", False),
    "disabled_models": ([], False),
    "ollama_base_url": (settings.OLLAMA_BASE_URL, False),
}


def init_db() -> None:
    from app import models  # noqa: F401

    ensure_directories()
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        for key, (val, is_secret) in DEFAULT_SYSTEM_SETTINGS.items():
            existing = db.query(models.SystemSetting).filter(models.SystemSetting.key == key).first()
            if not existing:
                db.add(
                    models.SystemSetting(
                        key=key,
                        value_json=json.dumps(val),
                        is_secret=is_secret,
                        updated_at=datetime.now(timezone.utc),
                    )
                )
        db.commit()
    finally:
        db.close()
