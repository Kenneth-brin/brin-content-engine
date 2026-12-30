"""Calling Claude.

Every call goes through Claude.create(), which:
  - refuses a model missing from engine/prices.py before anything is paid,
  - checks the monthly spend cap first (costs.ensure_budget),
  - records what the call cost afterwards, searches included,
  - keeps a running total so a caller can stop at its own ceiling.

structured() is for steps without web tools (planning, judging): the answer
is constrained to a JSON schema. Steps with web search use a strict custom
tool instead, because web search always adds citations and citations do not
mix with structured output.

Server-side refusal fallbacks are deliberately off: a declined attempt is not
in the top-level usage, so the cost log would undercount. A refusal raises
Refused and the step is skipped and reported instead.
"""

from __future__ import annotations

import base64
import json
import logging
from decimal import Decimal
from typing import Any

from . import costs
from .costs import Usage
from .prices import UnknownModel, token_prices
from .services import Services

log = logging.getLogger(__name__)

OPUS = "claude-opus-5-5"
SONNET = "claude-sonnet-5-5"
HAIKU = "claude-haiku-5-5"

DEFAULT_MAX_TOKENS = 16000  # non-streaming; keeps responses inside the SDK's HTTP timeout


class LLMError(RuntimeError):
    pass


class Refused(LLMError):
    """Claude declined (stop_reason refusal)."""


class Truncated(LLMError):
    """The answer hit max_tokens and is incomplete."""


def _field(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def usage_of(response: Any) -> tuple[Usage, int]:
    """The response's token counts as a Usage, plus the number of web fetches."""
    u = _field(response, "usage")
    creation = _field(u, "cache_creation")
    if creation is not None:
        write_5m = _field(creation, "ephemeral_5m_input_tokens", 0) or 0
        write_1h = _field(creation, "ephemeral_1h_input_tokens", 0) or 0
    else:
        write_5m, write_1h = _field(u, "cache_creation_input_tokens", 0) or 0, 0
    server = _field(u, "server_tool_use")
    usage = Usage(
        input_tokens=_field(u, "input_tokens", 0) or 0,
        output_tokens=_field(u, "output_tokens", 0) or 0,
        cache_read_tokens=_field(u, "cache_read_input_tokens", 0) or 0,
        cache_write_5m_tokens=write_5m,
        cache_write_1h_tokens=write_1h,
        web_searches=_field(server, "web_search_requests", 0) or 0,
    )
    return usage, _field(server, "web_fetch_requests", 0) or 0


def check_stop(response: Any, step: str) -> None:
    reason = _field(response, "stop_reason")
    if reason == "refusal":
        details = _field(response, "stop_details")
        raise Refused(f"{step}: Claude declined (category: {_field(details, 'category') or 'not given'}).")
    if reason == "max_tokens":
        raise Truncated(f"{step}: the answer was cut off at max_tokens.")


def first_text(response: Any) -> str:
    for block in _field(response, "content", []) or []:
        if _field(block, "type") == "text":
            return _field(block, "text", "")
    raise LLMError("The response had no text.")


class Claude:
    """One caller's handle on Claude, with its own running cost total."""

    def __init__(self, services: Services, client: Any = None, run_id: int | None = None):
        if client is None:
            import anthropic  # only where real calls happen; tests pass a stand-in

            client = anthropic.Anthropic(max_retries=3)
        self.client = client
        self.services = services
        self.run_id = run_id
        self.research_run_id: int | None = None  # set by research, so each call is tagged with its run
        self.spent = Decimal(0)
        self.searches = 0
        self.fetches = 0

    def create(self, *, step: str, model: str, **kwargs: Any) -> Any:
        token_prices(model, 0)  # raises UnknownModel before anything is paid
        settings, mailer = self.services.settings, self.services.mailer
        with self.services.sessions() as session:
            costs.ensure_budget(session, settings, mailer)
        response = self.client.messages.create(model=model, **kwargs)
        usage, fetches = usage_of(response)
        served = _field(response, "model") or model
        try:
            token_prices(served, 0)
        except UnknownModel:  # answered by a model we have no price for: log it at the requested model's price
            log.warning("%s: served by %s, which has no price; recorded at %s prices", step, served, model)
            served = model
        with self.services.sessions() as session:
            entry = costs.record_claude(
                session, step=step, model=served, usage=usage, run_id=self.run_id, research_run_id=self.research_run_id
            )
        self.spent += Decimal(entry.cost_usd)
        self.searches += usage.web_searches
        self.fetches += fetches
        return response

    def structured(
        self, *, step: str, model: str, system: str, prompt: str, schema: dict, effort: str, max_tokens: int = DEFAULT_MAX_TOKENS,
        images: list[bytes | tuple[str, bytes]] | None = None,
    ) -> dict:
        """One JSON answer. `images` (JPEGs, each with a name when its place matters) go before the prompt, for a question
        about a picture."""
        content: str | list[dict] = prompt
        if images:
            content = []
            for item in images:
                name, jpg = item if isinstance(item, tuple) else ("", item)
                content += [{"type": "text", "text": f"{name}:"}] if name else []
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                            "data": base64.b64encode(jpg).decode()}})
            content.append({"type": "text", "text": prompt})
        response = self.create(
            step=step,
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": content}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        )
        check_stop(response, step)
        try:
            return json.loads(first_text(response))
        except json.JSONDecodeError as exc:
            raise LLMError(f"{step}: the answer was not valid JSON ({exc.msg}).") from None
