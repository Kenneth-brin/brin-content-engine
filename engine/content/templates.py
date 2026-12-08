"""The reel and image templates (PLAN.md, Topic 4: templates, not an agent).

A template is a HyperFrames composition in reels/<id>/. Its slots, and the
longest text each slot can hold, are declared once, in the composition's
data-composition-variables attribute; this module reads them from there, so
the script writer and the composition can never disagree about a limit.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

REELS_DIR = Path(__file__).resolve().parents[2] / "reels"

_VARIABLES = re.compile(r"data-composition-variables='(.*?)'", re.DOTALL)


class TemplateError(RuntimeError):
    pass


@dataclass(frozen=True)
class Slot:
    id: str
    label: str
    max_length: int
    default: str


@dataclass(frozen=True)
class Template:
    id: str
    format: str  # reel or image
    description: str  # what the piece shows, for the script writer
    folder: Path
    # Check warnings the template has with any text, reviewed and accepted: (code, selector), "*" for any selector.
    accepted_warnings: frozenset[tuple[str, str]] = frozenset()

    @property
    def slots(self) -> dict[str, Slot]:
        return read_slots(self.folder / "index.html")

    @property
    def duration(self) -> float:
        return read_duration(self.folder / "index.html")


_ROOT_DURATION = re.compile(r'data-composition-id="[^"]+"[^>]*?data-duration="([0-9.]+)"')


@cache
def read_duration(path: Path) -> float:
    match = _ROOT_DURATION.search(path.read_text(encoding="utf-8"))
    if match is None:
        raise TemplateError(f"{path} has no root data-duration.")
    return float(match.group(1))


@cache
def read_slots(path: Path) -> dict[str, Slot]:
    match = _VARIABLES.search(path.read_text(encoding="utf-8"))
    if match is None:
        raise TemplateError(f"{path} declares no composition variables.")
    try:
        declared = json.loads(html.unescape(match.group(1)))
    except json.JSONDecodeError as exc:
        raise TemplateError(f"{path}: the composition variables are not valid JSON ({exc.msg}).") from None
    slots = {}
    for v in declared:
        if not isinstance(v.get("maxLength"), int) or v["maxLength"] < 1:
            raise TemplateError(f"{path}: variable {v.get('id')!r} has no maxLength.")
        slots[v["id"]] = Slot(v["id"], v.get("label", v["id"]), v["maxLength"], v.get("default", ""))
    return slots


THREE_THINGS = Template(
    id="three-things",
    format="reel",
    folder=REELS_DIR / "three-things",
    description=(
        "\"Three things it will not do, whoever asks\": 28 seconds, no voiceover, watched muted. A phone call on "
        "the product's demo line, shown as the product's own chat card with the time of the call at the top. Three "
        "times the caller tries to get the line to do something it will not do: give medical advice, talk about a "
        "topic the practice ruled out (a discount, insurance), handle an emergency itself. Each time the line answers "
        "with its real words, and a short "
        "rule is written in big type under the card. Then the three rules stack, the closing line is written, and an "
        "end card shows the call to action and the link. The first question is also the hook: it fills the screen "
        "alone for the first 2 seconds."
    ),
    accepted_warnings=frozenset({
        ("timeline_track_too_dense", "*"),  # one file on purpose: the variables live in one place
        ("nested_structure_needs_subcomposition", "*"),
        ("outside_safe_zone", "span.live"),  # the card's header, caught mid-lift as it leaves the frame
        ("outside_safe_zone", "span.clock"),
    }),
)

TEMPLATES: dict[str, Template] = {THREE_THINGS.id: THREE_THINGS}
REEL_TEMPLATES = [t for t in TEMPLATES.values() if t.format == "reel"]
IMAGE_TEMPLATES = [t for t in TEMPLATES.values() if t.format == "image"]  # none yet: they come after the reels
