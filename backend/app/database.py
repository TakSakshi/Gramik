import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import get_settings


def normalize_database_url(url: str) -> str:
    """Ensure Render/Vercel/Neon postgres:// URLs work cleanly with SQLAlchemy 2 + psycopg2."""
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg2://", 1)
    if url.startswith("postgresql://") and "+psycopg2" not in url:
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


def resolve_database_url() -> str:
    """Pick explicit DATABASE_URL or Vercel/Neon POSTGRES_URL fallbacks."""
    settings = get_settings()
    env_db = os.environ.get("DATABASE_URL")
    if env_db:
        return normalize_database_url(env_db)
    if settings.POSTGRES_URL_NON_POOLING:
        return normalize_database_url(settings.POSTGRES_URL_NON_POOLING)
    if settings.POSTGRES_URL:
        return normalize_database_url(settings.POSTGRES_URL)
    return normalize_database_url(settings.DATABASE_URL)


engine = create_engine(
    resolve_database_url(),
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency providing a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
