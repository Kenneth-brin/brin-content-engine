"""Database connection. SQLite on a laptop and in tests, Supabase Postgres in production."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def make_engine(database_url: str) -> Engine:
    if database_url.startswith("sqlite"):
        return create_engine(database_url, connect_args={"check_same_thread": False})
    # pool_pre_ping: a connection the pooler dropped overnight is replaced, not failed.
    # connect_timeout: a paused or unreachable database fails in seconds, not minutes.
    return create_engine(
        database_url, pool_pre_ping=True, pool_size=5, max_overflow=5, connect_args={"connect_timeout": 10}
    )


def include_in_migrations(name: str | None, type_: str, parent_names: dict) -> bool:
    """For Alembic's autogenerate and check: Procrastinate's tables belong to
    Procrastinate, so they are never proposed for removal."""
    if type_ == "table" and (name or "").startswith("procrastinate"):
        return False
    return True


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)
