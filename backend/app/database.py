"""Database engine / session management with MySQL-first, SQLite-fallback logic."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import PROJECT_ROOT, get_settings

logger = logging.getLogger("mrms.db")


class Base(DeclarativeBase):
    """Declarative base for every ORM model."""


_engine: Engine | None = None
_SessionLocal: sessionmaker | None = None
_resolved_url: str | None = None


def _apply_sqlite_pragmas(engine: Engine) -> None:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):  # pragma: no cover - driver hook
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def _build_engine(url: str) -> Engine:
    kwargs: dict = {"echo": get_settings().db_echo, "future": True}
    if url.startswith("sqlite"):
        if "///" in url and not url.startswith("sqlite:////"):
            rel = url.split("///", 1)[1]
            if rel and rel != ":memory:":
                target = Path(rel)
                if not target.is_absolute():
                    target = PROJECT_ROOT / target
                target.parent.mkdir(parents=True, exist_ok=True)
                url = "sqlite:///" + target.as_posix()
        kwargs["connect_args"] = {"check_same_thread": False}
        engine = create_engine(url, **kwargs)
        _apply_sqlite_pragmas(engine)
        return engine
    settings = get_settings()
    kwargs.update(
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    return create_engine(url, **kwargs)


def get_engine() -> Engine:
    global _engine, _SessionLocal, _resolved_url
    if _engine is not None:
        return _engine
    settings = get_settings()
    primary = settings.database_url
    try:
        engine = _build_engine(primary)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        _engine, _resolved_url = engine, primary
        logger.info("Connected to database: %s", _mask(primary))
    except Exception as exc:  # pragma: no cover - depends on environment
        if not settings.allow_sqlite_fallback or primary.startswith("sqlite"):
            raise
        logger.warning(
            "Primary database unavailable (%s). Falling back to SQLite at %s",
            exc.__class__.__name__,
            settings.sqlite_fallback_url,
        )
        _engine = _build_engine(settings.sqlite_fallback_url)
        _resolved_url = settings.sqlite_fallback_url
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False, future=True)
    return _engine


def session_factory() -> sessionmaker:
    if _SessionLocal is None:
        get_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def SessionLocal() -> Session:  # noqa: N802 - convenience factory
    return session_factory()()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def active_database_url() -> str:
    get_engine()
    return _resolved_url or get_settings().database_url


def is_sqlite() -> bool:
    return active_database_url().startswith("sqlite")


def reset_engine() -> None:
    """Drop cached engine state (used by tests)."""
    global _engine, _SessionLocal, _resolved_url
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
    _resolved_url = None


def _mask(url: str) -> str:
    if "@" not in url:
        return url
    scheme, rest = url.split("://", 1)
    creds, host = rest.split("@", 1)
    user = creds.split(":", 1)[0]
    return scheme + "://" + user + ":***@" + host
