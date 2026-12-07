"""The pause switch. A paused engine runs no scheduled job until resumed."""

from __future__ import annotations

from sqlalchemy.orm import Session

from .models import EngineState, utcnow

PAUSED = "paused"


def is_paused(session: Session) -> bool:
    row = session.get(EngineState, PAUSED)
    return row is not None and row.value == "1"


def set_paused(session: Session, paused: bool, by: str) -> None:
    row = session.get(EngineState, PAUSED)
    if row is None:
        row = EngineState(key=PAUSED, value="0")
        session.add(row)
    row.value = "1" if paused else "0"
    row.updated_at = utcnow()
    row.updated_by = by
    session.commit()
