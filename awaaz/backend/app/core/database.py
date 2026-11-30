import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool, StaticPool
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


engine_options = {"pool_pre_ping": True}
if settings.database_url.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False}
    if settings.database_url in {"sqlite://", "sqlite:///:memory:"}:
        engine_options["poolclass"] = StaticPool
elif "pooler.supabase.com" in settings.database_url:
    # Supavisor does not support named prepared statements across pooled connections.
    engine_options["connect_args"] = {"prepare_threshold": None}

# Vercel's serverless functions have no long-lived connection pool.
if settings.upload_backend == "db" or os.environ.get("VERCEL"):
    engine_options["poolclass"] = NullPool

engine = create_engine(settings.database_url, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
