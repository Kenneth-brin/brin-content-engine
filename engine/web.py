"""The web service: the health check, the pages behind the ideas email's buttons, and the
dashboard's private API (engine/dashboard/api.py), which only the Next.js server calls.

Opening a link only shows a page (email scanners open every link); picking
and suggesting happen when the page's own button is pressed (a POST). Every
value on a page is escaped. Pages are never cached or indexed.
"""

from __future__ import annotations

import logging
from html import escape
from urllib.parse import parse_qs

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from .config import SettingsError, zone_words
from .dashboard.api import make_router
from .ideas import flow
from .ideas.emails import ACCENT, FORMAT_NAMES, INK, MUTED, PAPER
from .services import Services, get_services

log = logging.getLogger(__name__)

HEADERS = {"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer"}
MAX_FORM_BYTES = 8_000


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    html = (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        '<meta name=viewport content="width=device-width,initial-scale=1"><meta name=robots content=noindex>'
        f"<title>{escape(title)}</title></head>"
        f'<body style="margin:0;background:{PAPER};color:{INK};font-family:Geist,Helvetica,Arial,sans-serif;'
        f'font-size:16px;line-height:1.5"><main style="max-width:620px;margin:0 auto;padding:40px 20px">'
        f'<h1 style="font-family:Fraunces,Georgia,serif;font-size:26px;margin:0 0 16px">{escape(title)}</h1>{body}'
        "</main></body></html>"
    )
    return HTMLResponse(html, status_code=status, headers=HEADERS)


def _button(label: str) -> str:
    return (f'<button type=submit style="background:{ACCENT};color:#fff;border:0;border-radius:999px;padding:12px 22px;'
            f'font-size:16px;font-weight:600;cursor:pointer">{escape(label)}</button>')


def _idea_block(idea) -> str:
    return (f'<div style="background:#fff;border:1px solid #e8e1d6;border-radius:14px;padding:16px 18px;margin:0 0 18px">'
            f'<div style="font-size:13px;color:{MUTED}">{escape(FORMAT_NAMES.get(idea.format, idea.format))}</div>'
            f'<h2 style="font-size:19px;margin:6px 0">{escape(idea.title)}</h2><p style="margin:6px 0">{escape(idea.hook)}</p>'
            f'<p style="margin:6px 0;color:{MUTED}">{escape(idea.angle)}</p></div>')


async def _form_field(request: Request, name: str) -> str:
    """One field of a small form. A body over MAX_FORM_BYTES is refused without reading the rest of it."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_FORM_BYTES:
        return ""
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_FORM_BYTES:
            return ""
    return (parse_qs(body.decode("utf-8", errors="replace")).get(name) or [""])[0]


def create_app(services: Services | None = None) -> FastAPI:
    app = FastAPI(title="Brin content engine", docs_url=None, redoc_url=None, openapi_url=None)

    def svc() -> Services:
        return services or get_services()

    app.include_router(make_router(svc))

    @app.get("/health")
    def health():
        try:
            current = svc()
        except SettingsError as exc:  # names the setting, never its value
            log.error("Health check: settings problem: %s", exc)
            return JSONResponse({"ok": False, "settings": "invalid"}, status_code=503)
        try:
            with current.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:  # a paused or unreachable database
            log.warning("Health check: database unreachable (%s)", type(exc).__name__)
            return JSONResponse({"ok": False, "database": "unreachable"}, status_code=503)
        return {"ok": True}

    # ---------------------------------------------------------------- picking

    def _pick_page(result: flow.PickResult) -> HTMLResponse:
        if result.status == "invalid":
            return _page("This link is not valid", "<p>Use the newest ideas email.</p>", 404)
        if result.status == "picked":
            return _page("Picked", _idea_block(result.idea) + "<p>Saved as today's content idea. Thank you.</p>")
        if result.status == "already":
            who = escape(result.picked_by or "someone")
            return _page("Today's idea is already picked",
                         f"<p>{who} picked <b>{escape(result.picked_title or 'an idea')}</b>. The first pick counts.</p>")
        if result.status == "closed":
            return _page("Picking has closed", f"<p>Picking closes at 3 PM {zone_words()}. The engine chooses its top idea then.</p>")
        return _page("Create this idea?", _idea_block(result.idea)
                     + f'<form method=post>{_button("Create this")}</form>'
                     + f'<p style="color:{MUTED};font-size:14px">The first pick of the day counts.</p>')

    @app.get("/pick/{token}")
    def pick_page(token: str):
        return _pick_page(flow.view_pick(svc(), token))

    @app.post("/pick/{token}")
    def pick_now(token: str):
        return _pick_page(flow.pick(svc(), token))

    # ---------------------------------------------------------------- suggesting

    def _suggest_page(result: flow.SuggestResult, text_value: str = "") -> HTMLResponse:
        if result.status == "invalid":
            return _page("This link is not valid", "<p>Use the newest ideas email.</p>", 404)
        if result.status == "queued":
            return _page("Thanks, got it", "<p>New ideas based on your suggestion will arrive by email in about 10 minutes.</p>")
        if result.status == "picked":
            return _page("Today's idea is already picked", "<p>Suggestions are for days when nothing has been picked yet.</p>")
        if result.status == "closed":
            return _page("Suggestions have closed", f"<p>Suggestions close at 3 PM {zone_words()}.</p>")
        if result.status == "busy":
            return _page("Please try again", "<p>Another suggestion arrived at the same moment. Send yours again.</p>")
        if result.status == "limit":
            return _page("That's today's limit", "<p>Three suggestion rounds a day is the limit. The ideas already sent still stand.</p>")
        problem = {
            "too_short": f"<p style=\"color:#a3341f\">Please write at least {flow.SUGGESTION_MIN} characters.</p>",
            "too_long": f"<p style=\"color:#a3341f\">Please keep it under {flow.SUGGESTION_MAX} characters.</p>",
        }.get(result.status, "")
        return _page("Suggest something", problem
                     + "<p>Say what you would like instead, for example a topic, a pain point or a format.</p>"
                     + "<form method=post><textarea name=suggestion rows=5 maxlength=1000 "
                     + 'style="width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #d8d0c4;'
                     + f'font:inherit">{escape(text_value)}</textarea><p>{_button("Send suggestion")}</p></form>'
                     + f'<p style="color:{MUTED};font-size:14px">{result.rounds_left} suggestion round(s) left today.</p>')

    @app.get("/suggest/{token}")
    def suggest_page(token: str):
        return _suggest_page(flow.view_suggest(svc(), token))

    @app.post("/suggest/{token}")
    async def suggest_now(token: str, request: Request):
        value = await _form_field(request, "suggestion")
        result = await run_in_threadpool(flow.suggest, svc(), token, value)  # database work off the event loop
        return _suggest_page(result, value)

    return app
