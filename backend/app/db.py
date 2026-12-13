"""SQLAlchemy engine/session bound to a dedicated PostgreSQL schema."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings


class Base(DeclarativeBase):
    pass


engine = create_engine(
    settings.database_url,
    # The search_path must travel with the connection itself: a plain SET is
    # rolled back when the pool resets the connection, which silently sent later
    # queries to public and produced "relation event does not exist".
    connect_args={"options": "-csearch_path=%s" % settings.db_schema},
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    future=True,
)


@event.listens_for(engine, "connect")
def _pin_search_path(dbapi_connection, connection_record) -> None:  # pragma: no cover - infra
    """Every pooled connection searches only the order-owned schema, never public."""
    with dbapi_connection.cursor() as cur:
        cur.execute('SET search_path TO "%s"' % settings.db_schema)
    dbapi_connection.commit()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def ensure_schema() -> None:
    """Create the dedicated schema when it does not exist yet (idempotent)."""
    with engine.begin() as conn:
        conn.execute(text('CREATE SCHEMA IF NOT EXISTS "%s"' % settings.db_schema))
