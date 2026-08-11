"""
database.py — SQLAlchemy engine, session management, DatabaseManager.
Supports SQLite (default) and PostgreSQL via DATABASE_URL env var.
"""
from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

load_dotenv()

DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./civiclens.db")

# SQLite needs check_same_thread disabled for FastAPI async usage
connect_args: dict = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    echo=False,          # set True for SQL debug output
    pool_pre_ping=True,
)

# Enable WAL mode for SQLite — dramatically improves concurrent read/write
if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal: sessionmaker[Session] = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""
    pass


# ---------------------------------------------------------------------------
# Dependency helper for FastAPI dependency injection
# ---------------------------------------------------------------------------

def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a DB session and closes it after use."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# DatabaseManager — OOP wrapper used by service layer
# ---------------------------------------------------------------------------

class DatabaseManager:
    """
    Provides transactional context manager and utility helpers.
    Used directly in service classes that need fine-grained transaction control.
    """

    @staticmethod
    @contextmanager
    def get_session() -> Generator[Session, None, None]:
        """Yields a session; rolls back on exception, closes on exit."""
        session: Session = SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    @staticmethod
    def init_db() -> None:
        """Create all database tables. Called from main.py on startup."""
        from app.models import Base as ModelBase  # noqa: F401 — needed for metadata
        ModelBase.metadata.create_all(bind=engine)
