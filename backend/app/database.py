import logging
import os
import threading
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)
_cloud_init_lock = threading.Lock()
_cloud_bootstrapped = False


def is_cloud_runtime() -> bool:
    """Detect cloud/production runtime (Vercel serverless or production env)."""
    return bool(
        os.environ.get("VERCEL")
        or os.environ.get("VERCEL_ENV")
        or get_settings().APP_ENV == "production"
    )


def normalize_database_url(url: str) -> str:
    """Ensure Render/Vercel/Neon postgres:// URLs work cleanly with SQLAlchemy 2 + psycopg2."""
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg2://", 1)
    if url.startswith("postgresql://") and "+psycopg2" not in url:
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


def resolve_database_url() -> str:
    """Pick explicit DATABASE_URL, Vercel/Neon POSTGRES_URL, or cloud SQLite fallback."""
    settings = get_settings()
    candidates = [
        (os.environ.get("DATABASE_URL") or "").strip(),
        (os.environ.get("POSTGRES_URL_NON_POOLING") or settings.POSTGRES_URL_NON_POOLING or "").strip(),
        (os.environ.get("POSTGRES_URL") or settings.POSTGRES_URL or "").strip(),
    ]
    for candidate in candidates:
        if candidate:
            if is_cloud_runtime() and ("localhost" in candidate or "127.0.0.1" in candidate):
                continue
            return normalize_database_url(candidate)

    fallback = (settings.DATABASE_URL or "").strip()
    if is_cloud_runtime() and (not fallback or "localhost" in fallback or "127.0.0.1" in fallback):
        return "sqlite:////tmp/gramik_vercel.db"
    if not fallback:
        return "sqlite:////tmp/gramik_local.db"
    return normalize_database_url(fallback)


_db_url = resolve_database_url()
if _db_url.startswith("sqlite:"):
    engine = create_engine(_db_url, connect_args={"check_same_thread": False})
else:
    engine = create_engine(
        _db_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        connect_args={"connect_timeout": 5},
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def ensure_cloud_initialized() -> None:
    """Ensure tables exist and demo accounts/data are seeded in cloud/serverless deployments."""
    global _cloud_bootstrapped
    if _cloud_bootstrapped or not is_cloud_runtime():
        return
    with _cloud_init_lock:
        if _cloud_bootstrapped:
            return
        try:
            import app.models  # noqa: F401
            from app.models import Agent

            inspector = inspect(engine)
            if not inspector.has_table("agent"):
                Base.metadata.create_all(bind=engine)
            probe = SessionLocal()
            try:
                has_agents = probe.query(Agent).count() > 0
            finally:
                probe.close()
            if not has_agents:
                from app.seed_data import seed_all

                seed_all(reset=False)
            _cloud_bootstrapped = True
        except Exception as exc:
            logger.warning("Cloud DB bootstrap skipped/failed: %s", exc)


def get_db():
    """FastAPI dependency providing a scoped database session."""
    ensure_cloud_initialized()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
