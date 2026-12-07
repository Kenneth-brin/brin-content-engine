"""The web service. Phase 0 only answers the health check; the confirmation
page and the suggestion form arrive in Phase 2."""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .config import SettingsError
from .services import Services, get_services

log = logging.getLogger(__name__)


def create_app(services: Services | None = None) -> FastAPI:
    app = FastAPI(title="Brin content engine", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health")
    def health():
        try:
            svc = services or get_services()
        except SettingsError as exc:  # names the setting, never its value
            log.error("Health check: settings problem: %s", exc)
            return JSONResponse({"ok": False, "settings": "invalid"}, status_code=503)
        try:
            with svc.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:  # a paused or unreachable database
            log.warning("Health check: database unreachable (%s)", type(exc).__name__)
            return JSONResponse({"ok": False, "database": "unreachable"}, status_code=503)
        return {"ok": True}

    return app
