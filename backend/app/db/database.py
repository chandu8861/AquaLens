from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker

from ..core.config import BACKEND_DIR, settings


def _normalize_sqlite_url(url: str) -> str:
    """Resolve relative sqlite paths (e.g. sqlite:///./aqualens.db from .env.example)
    against the backend directory so the DB location is cwd-independent."""
    if not url.startswith("sqlite:///"):
        return url
    raw_path = url[len("sqlite:///"):]
    if raw_path.startswith("/") and len(raw_path) > 2 and raw_path[2] == ":":
        return url  # already absolute Windows path sqlite:///C:/...
    if Path(raw_path).is_absolute():
        return url
    resolved = (BACKEND_DIR / raw_path).as_posix()
    return f"sqlite:///{resolved}"


DATABASE_URL = _normalize_sqlite_url(settings.database_url)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _record):
    try:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()
    except Exception:
        pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    if DATABASE_URL.startswith("sqlite"):
        from sqlalchemy import inspect as _inspect

        try:
            cols = {c["name"] for c in _inspect(engine).get_columns("inspections")}
            if cols and "source_origin" not in cols:
                with engine.begin() as conn:
                    conn.exec_driver_sql(
                        "ALTER TABLE inspections ADD COLUMN source_origin VARCHAR(32) DEFAULT 'live_scan'"
                    )
        except Exception:
            pass
        try:
            rcols = {c["name"] for c in _inspect(engine).get_columns("router_config")}
            additions = {
                "vision_provider": "VARCHAR(32) DEFAULT 'openrouter'",
                "vision_model": "VARCHAR(255) DEFAULT 'google/gemma-4-26b-a4b-it:free'",
                "vision_fallbacks_json": """TEXT DEFAULT '["google/gemma-4-31b-it:free", "openrouter/free"]'""",
                "summary_provider": "VARCHAR(32) DEFAULT 'openrouter'",
                "summary_model": "VARCHAR(255) DEFAULT 'google/gemma-4-31b-it:free'",
                "summary_fallbacks_json": """TEXT DEFAULT '["google/gemma-4-26b-a4b-it:free", "openrouter/free"]'""",
            }
            missing = {k: v for k, v in additions.items() if k not in rcols}
            if missing:
                with engine.begin() as conn:
                    for col, ddl in missing.items():
                        conn.exec_driver_sql(f"ALTER TABLE router_config ADD COLUMN {col} {ddl}")
        except Exception:
            pass
