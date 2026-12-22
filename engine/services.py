"""Everything a job or a page needs, built once from the settings."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from .config import Settings, use_zone
from .db import make_engine, make_session_factory
from .mailer import Mailer, make_mailer


@dataclass
class Services:
    settings: Settings
    engine: Engine
    sessions: sessionmaker[Session]
    mailer: Mailer


def build_services(settings: Settings, mailer: Mailer | None = None) -> Services:
    use_zone(settings.schedule_timezone)  # the clock follows the settings in every process
    engine = make_engine(settings.database_url)
    return Services(settings, engine, make_session_factory(engine), mailer or make_mailer(settings))


@lru_cache(maxsize=1)
def get_services() -> Services:
    return build_services(Settings.from_env())
