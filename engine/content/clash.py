"""Things running into each other (Kenneth, 30 Dec 2026: "some components hit each other"; 31 Dec: "that what i dont want
to happen").

clash.js measures it in the browser the HyperFrames check opens: which words are covered, and which moving things
overlap by their real shapes, about ten times a second, whatever the page says about itself. Here it becomes two lists:
words that cannot be read are a fault on code's word alone; things that touch are a question, put to the reviewer with a
picture of that very moment and a box around the place, because a hand may hold a phone and a car may not enter another."""

from __future__ import annotations

import base64
import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

SCRIPT = Path(__file__).with_name("clash.js")
_PART = re.compile(r"CLASH (\d+)/(\d+) ([A-Za-z0-9+/=]+)")

COVERED = 0.12  # of a line's letters under something else, at two moments (or 0.3 at one)
TOUCH = 0.05  # of the smaller thing
SAME_LINE = 0.15  # of one line's letters lying in another line's
BRIEF = 0.25  # seconds: shorter is a cut or a whip, not a collision anyone sees
MAX_ASKED = 10  # pictures for the reviewer, the worst first


@dataclass(frozen=True)
class Touch:
    """Two things in the same place, for the reviewer to judge."""

    at: float
    what: str
    where: tuple[int, int, int, int]
    weight: float


@dataclass
class Clashes:
    faults: list[str] = field(default_factory=list)  # certain: words that cannot be read
    touches: list[Touch] = field(default_factory=list)  # to be judged
    looked: bool = True  # False: it could not be measured, which is not the same as clean


def measuring(page: str) -> str:
    """The page with the measuring script in it."""
    script = f"<script>{SCRIPT.read_text(encoding='utf-8')}</script>"
    head, end, tail = page.rpartition("</body>")
    return head + script + end + tail if end else page + script


def measured(output: str) -> dict | None:
    """What the script answered, from the check's output; None when it did not, or not completely."""
    parts = {int(i): (int(n), text) for i, n, text in _PART.findall(output)}
    if not parts or any(n != len(parts) for n, _ in parts.values()):
        return None
    try:
        answer = json.loads(base64.b64decode("".join(parts[i][1] for i in sorted(parts))))
    except ValueError:
        return None
    return answer if isinstance(answer, dict) and "error" not in answer else None


def _spot(where) -> str:
    left, top, right, bottom = where
    return f"around x {left} to {right}, y {top} to {bottom}"


def judged(answer: dict) -> Clashes:
    """The measurement as faults and questions."""
    found = Clashes()
    asked: list[Touch] = []
    unread: set[str] = set()
    by_words: dict[str, list[dict]] = {}
    for c in answer["covered"]:
        by_words.setdefault(c["words"], []).append(c)
    for words, covers in by_words.items():
        worst = max(covers, key=lambda c: max(share for _, share in c["at"]))
        shares = [share for _, share in worst["at"]]
        at = next(t for t, share in worst["at"] if share == max(shares))
        if not worst["thin"] and (max(shares) >= 0.3 or sum(s >= COVERED for s in shares) >= 2):
            unread.add(words)
            found.faults.append(f"at {at:.1f} s the words {words} are covered by {worst['by']} "
                                f"({max(shares):.0%} of the letters), {_spot(worst['where'])}")
        elif max(shares) >= TOUCH:  # a line struck through words may be the joke
            asked.append(Touch(at, f"{worst['by']} runs across the words {words}", tuple(worst["where"]), 1 + max(shares)))

    step = float(answer.get("every") or 0.1)
    together: dict[tuple, list[tuple[dict, str]]] = {}
    for pair in answer["pairs"]:
        runs = [r for r in pair["runs"] if _collides(r, pair["words"], step)]
        if not runs or any(w and n in unread for w, n in zip(pair["words"], (pair["a"], pair["b"]), strict=True)):
            continue
        run = max(runs, key=lambda r: (r["to"] - r["from"] + step) * r["most"])
        if all(pair["words"]) and run["most"] >= SAME_LINE:
            found.faults.append(f"at {run['peak']:.1f} s the words {pair['a']} and {pair['b']} are on top of each other "
                                f"(from {run['from']:.1f} to {run['to']:.1f} s), {_spot(run['where'])}")
            continue
        front, back = (pair["a"], pair["b"]) if run["front"] >= 0.5 else (pair["b"], pair["a"])
        together.setdefault((front, round(run["from"])), []).append((run, back))
    crossed: dict[tuple, list[tuple[dict, str, str]]] = {}
    for (front, start), hits in together.items():  # one card over five things is one question
        run = max((r for r, _ in hits), key=lambda r: r["most"])
        crossed.setdefault((hits[0][1] if len(hits) == 1 else f"{front} {start}", start // 4), []).append(
            (run, front, ", ".join(back for _, back in hits[:5])))
    for hits in crossed.values():  # and so are five cars in one doorway
        run = max((r for r, _, _ in hits), key=lambda r: r["most"])
        front, behind = ", ".join(f for _, f, _ in hits[:5]), hits[0][2]
        words = any('"' in name for name in (front, behind))
        asked.append(Touch(run["peak"], f"{front} is over {behind} from {run['from']:.1f} to {run['to']:.1f} s", tuple(run["where"]),
                           run["most"] + (1 if words else 0)))
    found.touches = sorted(sorted(asked, key=lambda t: -t.weight)[:MAX_ASKED], key=lambda t: t.at)
    return found


def _collides(run: dict, words: list[bool], step: float) -> bool:
    if run["most"] < TOUCH or run["to"] - run["from"] + step < BRIEF:
        return False
    if all(words):  # two lines of words are never at home on each other
        return True
    if any(words):  # words lying wholly on something, or growing onto it, are at home there
        over = run["front"] >= 0.5 if words[0] else run["front"] < 0.5
        return not (over and max(run["first"], run["last"]) >= 0.9)
    if not (run["before"] or run["after"]):  # never seen apart: drawn as one picture
        return run["slid"] > 120
    return not (run["most"] >= 0.92 and max(run["first"], run["last"]) >= 0.92)  # one lands on the other, or leaves it


def boxed(jpg: bytes, where: tuple[int, int, int, int], page_width: int, folder: Path) -> bytes:
    """The picture with a red box around the place; the bare picture if the box could not be drawn."""
    left, top, right, bottom = where
    scale, name = f"iw/{page_width}", "-".join(map(str, where))
    bare, out = folder / f"{name}.jpg", folder / f"{name}-boxed.jpg"
    folder.mkdir(parents=True, exist_ok=True)
    bare.write_bytes(jpg)
    box = (f"drawbox=x={max(0, left - 14)}*{scale}:y={max(0, top - 14)}*{scale}:w={right - left + 28}*{scale}"
           f":h={bottom - top + 28}*{scale}:color=red:t=4")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(bare), "-vf", box, "-q:v", "4", str(out)], check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return jpg
    return out.read_bytes() if out.is_file() and out.stat().st_size else jpg


SYSTEM = """You check the motion of one short social video or image set for Brin Front Desk before it is posted. Code measured
places where two separate things overlap and took a picture of each at its worst moment, with a red box around the place
(the box is not part of the film). For each numbered place say whether a viewer would see an accident or something meant.

accident: things that should have their own space run into each other. A figure, a car or a card passes through or stops half
over another; a limb, a tail or a pencil lies across a label; a card's edge cuts through what is behind it so that neither
reads well; words sit half on and half off something; the old thing has not left when the new one arrives.
meant: one thing holds, wears, touches, sits on or stands behind another as it would in life; a panel lies cleanly over a
scene that is plainly background now; a word is struck out or crushed as the joke; the overlap is so small or so well
hidden that nobody would notice.

The people who made this do not want things bumping into each other: when a viewer would notice it and it does not look
planned, it is an accident. For an accident give the smallest change that parts them, in one sentence: which one moves, where
to or when."""

SCHEMA = {
    "type": "object",
    "properties": {
        "places": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"number": {"type": "integer"}, "seen": {"type": "string"},
                               "verdict": {"type": "string", "enum": ["accident", "meant"]}, "fix": {"type": "string"}},
                "required": ["number", "seen", "verdict", "fix"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["places"],
    "additionalProperties": False,
}


def same(one: Touch, other: Touch) -> bool:
    """The same things, touching at the same time in the same place: nobody moved them since."""
    return (one.what.split(" from ")[0] == other.what.split(" from ")[0] and abs(one.at - other.at) <= 0.5
            and all(abs(a - b) <= 12 for a, b in zip(one.where, other.where, strict=True)))


def ask(claude, model: str, touches: list[Touch], pictures: list[bytes], board: str = "") -> tuple[list[str], list[Touch]]:
    """The reviewer's answer on each touch: the accidents, as problems, and the touches that are meant."""
    if not touches:
        return [], []
    listed = "\n".join(f"{n}. at {t.at:.1f} s: {t.what}" for n, t in enumerate(touches, 1))
    verdict = claude.structured(
        step="content.brag-clash", model=model, system=SYSTEM, schema=SCHEMA, effort="medium", max_tokens=6000,
        prompt=f"The places, in the order of the pictures above:\n{listed}"
               + (f"\n\nThe storyboard, for what is meant:\n{board}" if board else ""),
        images=[(f"place {n}, {t.at:.1f} s", jpg) for n, (t, jpg) in enumerate(zip(touches, pictures, strict=True), 1)])
    problems, meant = [], []
    for place in verdict.get("places") or []:
        n = place.get("number")
        if not isinstance(n, int) or not 1 <= n <= len(touches):
            continue
        t = touches[n - 1]
        if place.get("verdict") == "accident":
            problems.append(f"at {t.at:.1f} s {place.get('seen')} ({t.what}, {_spot(t.where)}). Fix: {place.get('fix')}")
        else:
            meant.append(t)
    return problems, meant
