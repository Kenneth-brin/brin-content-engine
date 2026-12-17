"""The dashboard's private API, called only by the Next.js server (web/) in the same container.

Every call carries X-Internal-Token, the secret start.sh makes at each boot; without
INTERNAL_API_TOKEN set, every call is refused (503). Calls for a signed-in person also carry
their session as "Authorization: Bearer <session>". Answers are never cached.

No `from __future__ import annotations` here: FastAPI must see the real types of the
dependencies made inside make_router.
"""

import secrets
from typing import Annotated, Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from ..services import Services
from . import auth, review_again, views, withdraw

NO_STORE = {"Cache-Control": "no-store"}


class SignInRequest(BaseModel):
    email: str = Field(max_length=auth.MAX_EMAIL_LENGTH)


class CompleteRequest(BaseModel):
    token: str = Field(max_length=auth.MAX_TOKEN_LENGTH)


def _json(body: dict, status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers=NO_STORE)


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    return header[7:].strip() if header.lower().startswith("bearer ") else ""


def make_router(svc: Callable[[], Services]) -> APIRouter:
    def internal(request: Request) -> Services:
        services = svc()
        expected = services.settings.internal_api_token
        if not expected:
            raise HTTPException(503, "The dashboard API is off")
        given = request.headers.get("x-internal-token", "")
        if not secrets.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
            raise HTTPException(403, "Not allowed")
        return services

    Internal = Annotated[Services, Depends(internal)]

    def signed_in(request: Request, services: Internal) -> tuple[Services, str]:
        email = auth.who(services, _bearer(request))
        if email is None:
            raise HTTPException(401, "Sign in again")
        return services, email

    User = Annotated[tuple[Services, str], Depends(signed_in)]
    router = APIRouter(prefix="/api/dash")

    @router.post("/sign-in")
    def sign_in(body: SignInRequest, services: Internal):
        auth.request_link(services, body.email)
        return _json({"ok": True})  # the same answer whatever the address

    @router.post("/sign-in/complete")
    def complete(body: CompleteRequest, services: Internal):
        done = auth.complete(services, body.token)
        if done is None:
            return _json({"ok": False, "error": "This link has expired or was already used."}, 400)
        return _json({"ok": True, "session": done.token, "email": done.email, "expires_at": done.expires_at.isoformat()})

    @router.post("/sign-out")
    def sign_out(request: Request, services: Internal):
        auth.sign_out(services, _bearer(request))
        return _json({"ok": True})

    @router.get("/me")
    def me(user: User):
        return _json({"email": user[1]})

    @router.get("/overview")
    def overview(user: User):
        return _json(views.overview(user[0]))

    @router.get("/posts")
    def posts(user: User, limit: int = 50, before: int | None = None):
        return _json(views.posts(user[0], limit, before))

    @router.get("/posts/{piece_id}")
    def post(piece_id: int, user: User):
        found = views.post(user[0], piece_id)
        if found is None:
            return _json({"error": "No such post"}, 404)
        return _json(found)

    @router.get("/posts/{piece_id}/media")
    def post_media(piece_id: int, user: User):
        found = views.media(user[0], piece_id)
        if found is None:
            return _json({"error": "The file is not on this server (it is made again if needed)"}, 404)
        path, media_type = found
        return FileResponse(path, media_type=media_type, headers=NO_STORE)

    @router.get("/posts/{piece_id}/thumb")
    def post_thumb(piece_id: int, user: User):
        path = views.thumbnail(user[0], piece_id)
        if path is None:
            return _json({"error": "No picture of this post on this server"}, 404)
        return FileResponse(path, media_type="image/jpeg", headers=NO_STORE)

    @router.post("/posts/{piece_id}/withdraw")
    def post_withdraw(piece_id: int, user: User):
        result = withdraw.withdraw(user[0], piece_id, user[1])
        if result is None:
            return _json({"error": "No such post"}, 404)
        return _json({"ok": result.ok, "message": result.message}, 200 if result.ok else 409)

    @router.post("/posts/{piece_id}/review-again")
    def post_review_again(piece_id: int, user: User):
        result = review_again.ask_again(user[0], piece_id, user[1])
        if result is None:
            return _json({"error": "No such post"}, 404)
        return _json({"ok": result.ok, "message": result.message}, 200 if result.ok else 409)

    @router.get("/insights")
    def insights(user: User):
        return _json(views.insights(user[0]))

    @router.get("/weeks")
    def weeks(user: User, count: int = 8):
        return _json(views.weeks(user[0], count))

    @router.post("/pause")
    def pause(user: User):
        return _json(views.set_paused(user[0], True, user[1]))

    @router.post("/resume")
    def resume(user: User):
        return _json(views.set_paused(user[0], False, user[1]))

    return router
