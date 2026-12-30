"""The editor agent (PLAN.md Topic 9, step 3): for a reel idea no template fits, Opus designs the reel itself, the way
/brag made the hand-made reels: it writes the scenes, looks at frames of what it built, and revises until it is clean.

The agent writes only the inside of a page: its CSS, its scenes' HTML, its timeline and which sound accents play when.
Code wraps that in the series' page (reels/components/base.html: the calm theme, the fonts, the helpers, the music bed),
so the look cannot drift, and holds every build to locks it cannot talk its way past:

- colours only from the palette, only the brand's two faces, no fonts, scripts, media or addresses of its own;
- the timeline animates; it never writes text, reads a clock or rolls a die;
- every text on screen sits in a marked element: data-text (the reel's own words), data-said (the product's sentence,
  checked word for word against lines.py), data-label (a label from the product's screens), data-detail (a small made-up
  detail: a time, a first name, a 555 number);
- scenes are 15 to 30 s in all, each long enough to read its longest text;
- the HyperFrames check, as for every template.

The agent finishes by writing the captions; the gate is then the one every piece goes through: the caption rules, every
text shown repeated, the compliance rules on every word, and the Opus review. Limits per reel: turns, builds, looks and a
spend ceiling, checked before every paid call.
"""

from __future__ import annotations

import base64
import copy
import json
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from .. import compliance
from ..config import zone
from ..knowledge import KnowledgeBase
from ..llm import OPUS, Claude, _field
from ..models import Idea
from . import captions as cap
from .components import COMPONENTS_DIR, FPS, MAX_SECONDS, MIN_SECONDS, read_frames
from .lines import ACCEPTED_SHAPE, LINES, OFFER_SHAPE, SAID
from .render import CHECK_TIMEOUT_S, SAFE_ZONE, RenderError, _run, check_could_not_run, check_problems, command_line
from .script import (
    REVIEW_EFFORT, REVIEW_SCHEMA, REVIEW_SYSTEM, _idea_block, _lines_block, _pain_point_block, _product_facts, _section,
    _tidy, review_prompt,
)
from .templates import Template

EDITOR = "editor"  # Piece.template of a reel the editor designed
REPO = Path(__file__).resolve().parents[2]
BLUEPRINT = REPO / "docs" / "REEL-BLUEPRINT.md"
EXAMPLE = REPO / "reels" / "held-for-approval" / "index.html"  # a hand-made reel, made with /brag
BASE = COMPONENTS_DIR / "base.html"


@dataclass(frozen=True)
class Limits:
    turns: int = 16
    builds: int = 8
    looks: int = 6
    frames_per_look: int = 6
    ceiling_usd: float = 1.50


# ---------------------------------------------------------------- what the page may show

# The palette: the series' tokens (base.html :root), white, and the shades the hand-made reels use for washes.
PALETTE = {"#faf7f1", "#1e1810", "#4a4036", "#6b6257", "#e6dfd3", "#fffdf8", "#f4efe6", "#17ead9", "#6078ea", "#4356c9",
           "#4f66d9", "#14702f", "#177087", "#ffffff", "#000000"}
_RGB_OK = {(250, 247, 241), (30, 24, 16), (74, 64, 54), (107, 98, 87), (230, 223, 211), (255, 253, 248), (244, 239, 230),
           (23, 234, 217), (96, 120, 234), (67, 86, 201), (79, 102, 217), (20, 112, 47), (23, 112, 135), (255, 255, 255),
           (0, 0, 0)}
FACES = {"fraunces", "geist", "serif", "sans-serif", "inherit"}
TOKENS = ("--ground", "--ink", "--ink-2", "--ink-3", "--line", "--card", "--bubble", "--accent", "--link", "--button",
          "--good", "--accent-wash", "--lockup-text")

# Labels on the product's own screens (docs/research/product-material.md, as the components draw them), and the labels
# the product puts on calls (lines.py: tag, kind, outcome).
UI_LABELS = frozenset({
    "Demo line", "Caller", "Brin", "Calendar", "Waiting for you", "Request", "Approve", "Calls", "Recommended next step",
    "Answers your line can give", "Accept", "Accepted", "Skip", "On", "What we found on your website",
    "What your line will say", "Front Desk", "calling", "Brin Front Desk",
} | {v for li in LINES for v in (li.tag, li.kind, li.outcome) if v})
_ASKED_FOR = re.compile(r"Asked for: \w+ \d{1,2} \w+ at \d{1,2}:\d{2} (AM|PM)")
_TIME = r"\d{1,2}:\d{2} (?:AM|PM)"
_OFFER = re.compile(re.escape(OFFER_SHAPE).replace(r"\{t1\}", _TIME).replace(r"\{t2\}", _TIME).replace(r"\{t3\}", _TIME)
                    .replace(r"\{offer_day\}", r"\w+").replace(r"\{offer_date\}", r"\d{1,2} \w+"))
_ACCEPTED = re.compile(re.escape(ACCEPTED_SHAPE).replace(r"\{question\}", ".+"))
SENTENCES = tuple(li.text for li in LINES) + tuple(s.text for s in SAID)

SFX = {"drop_001.ogg": 0.11, "drop_002.ogg": 0.19, "click_002.ogg": 0.01, "keypress-004.wav": 0.25,
       "keypress-011.wav": 0.25, "keypress-019.wav": 0.25, "keypress-026.wav": 0.25}
ACCEPTED_WARNINGS = frozenset({("timeline_track_too_dense", "*"), ("nested_structure_needs_subcomposition", "*")})

_FORBIDDEN_JS = (
    (re.compile(r"\.(textContent|innerHTML|innerText|outerHTML)\s*=|insertAdjacent(HTML|Text)|createTextNode|"
                r"document\.write"), "the timeline may not write text (text lives in the marked elements)"),
    (re.compile(r"Math\.random|Date\b|performance\.now|setTimeout|setInterval|requestAnimationFrame"),
     "no clock, timer or randomness: everything is a function of timeline time"),
    (re.compile(r"\bfetch\b|XMLHttpRequest|import\s*\(|\bimport\s|<script|</script"), "no loading of anything"),
    (re.compile(r"`"), "no template literals (the check refuses them in selectors; use string concatenation)"),
)


def said_problem(text: str) -> str | None:
    if text in SENTENCES or _OFFER.fullmatch(text) or _ACCEPTED.fullmatch(text):
        return None
    return f'data-said "{text}" is not one of the product\'s sentences, word for word'


def label_problem(text: str) -> str | None:
    if text in UI_LABELS or _ASKED_FOR.fullmatch(text):
        return None
    return f'data-label "{text}" is not a label on the product\'s screens (use data-text for your own words)'


def detail_problem(text: str) -> str | None:
    if len(text) > 24 or len(text.split()) > 3:
        return f'data-detail "{text}" is too long for a detail (at most 3 words): use data-text'
    digits = re.sub(r"\D", "", text)
    if len(digits) >= 7 and "555" not in digits:
        return f'data-detail "{text}" looks like a phone number: made-up numbers use 555'
    return None


# ---------------------------------------------------------------- reading the page the agent wrote


@dataclass
class Shown:
    kind: str  # text, said, label, detail
    text: str
    scene: int  # 1-based


_MARKS = ("data-text", "data-said", "data-label", "data-detail")
_VOID = {"img", "br", "hr", "input", "meta", "link", "source", "wbr", "area", "col", "embed", "track", "param"}


class _Reader(HTMLParser):
    """Every marked text in order, the scenes with their timing, and anything not allowed in a scene's markup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str | None, bool]] = []  # (tag, mark, hidden)
        self.buffers: list[list[str]] = []
        self.shown: list[Shown] = []
        self.scenes: list[dict[str, str]] = []
        self.problems: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag in ("script", "style", "audio", "video", "iframe", "link", "object", "embed", "template"):
            self.problems.append(f"<{tag}> is not allowed in scenes (code adds the sound; styles go in styles)")
        for name in ("src", "href", "srcset"):
            if name in a and not a[name].startswith("assets/brand/"):
                self.problems.append(f'{name}="{a[name]}": only images under assets/brand/ may be used')
        if "style" in a and re.search(r"url\(|font-family", a["style"]):
            self.problems.append("an inline style may not load anything or change the face")
        if any(k.startswith("on") for k in a):
            self.problems.append(f"<{tag}> has an event handler; animation goes in the timeline")
        if not self.stack:
            classes = a.get("class", "").split()
            if tag != "div" or "scene" not in classes or "clip" not in classes:
                self.problems.append(f'every top-level element must be a scene: <div class="clip scene" ...>, not <{tag}>')
            else:
                self.scenes.append(a)
        if tag in _VOID:
            return
        marks = [m for m in _MARKS if m in a]
        if len(marks) > 1:
            self.problems.append(f"<{tag}> carries more than one of {', '.join(_MARKS)}")
        hidden = "src" in a.get("class", "").split() or (bool(self.stack) and self.stack[-1][2])
        mark = marks[0] if marks else None
        if mark and any(m for _, m, _ in self.stack):
            self.problems.append(f"<{tag} {mark}> is inside another marked element")
        self.stack.append((tag, mark, hidden))
        if mark:
            self.buffers.append([])

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID or not self.stack:
            return
        while self.stack:
            open_tag, mark, _ = self.stack.pop()
            if mark:
                text = " ".join("".join(self.buffers.pop()).split())
                if text:
                    self.shown.append(Shown(mark.removeprefix("data-"), text, len(self.scenes)))
            if open_tag == tag:
                break

    def handle_data(self, data: str) -> None:
        if not data.strip():
            if self.buffers:
                self.buffers[-1].append(" ")  # the space between two word spans
            return
        if self.stack and self.stack[-1][2]:
            self.problems.append(f'hidden text "{data.strip()[:40]}": nothing on the page may be hidden text')
            return
        if not self.buffers:
            self.problems.append(f'text "{data.strip()[:40]}" is not inside a data-text, data-said, data-label or '
                                 f"data-detail element")
            return
        self.buffers[-1].append(data)


def css_problems(css: str) -> list[str]:
    problems = []
    for hexcode in re.findall(r"#[0-9a-fA-F]{3,8}\b", css):
        full = hexcode.lower()
        if len(full) == 4:
            full = "#" + "".join(c * 2 for c in full[1:])
        if full[:7] not in PALETTE:
            problems.append(f"colour {hexcode} is not in the palette")
    for r, g, b in re.findall(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", css):
        if (int(r), int(g), int(b)) not in _RGB_OK:
            problems.append(f"colour rgb({r}, {g}, {b}) is not in the palette")
    if re.search(r"\b(hsla?|oklch|lab|lch|color-mix)\(", css):
        problems.append("colours are written as palette hex, rgb() or the series' var(--...) tokens only")
    for faces in re.findall(r"font-family\s*:\s*([^;}]+)", css):
        for face in faces.split(","):
            if face.strip().strip("\"'").lower() not in FACES:
                problems.append(f"face {face.strip()} is not the brand's (Fraunces or Geist)")
    if re.search(r"@import|@font-face|url\((?!\s*['\"]?assets/brand/)", css):
        problems.append("styles may not load fonts, stylesheets or files (only images under assets/brand/)")
    for token in TOKENS:
        if re.search(re.escape(token) + r"\s*:", css):
            problems.append(f"the series' token {token} may not be redefined")
    if re.search(r"(^|[\s,}])(html|body|:root|#root)\s*[{,]", css):
        problems.append("styles may not restyle the page itself (html, body, :root, #root)")
    return problems


@dataclass
class Draft:
    styles: str = ""
    scenes: str = ""
    timeline: str = ""
    sfx: list[dict] = field(default_factory=list)


@dataclass
class Built:
    problems: list[str]  # code's locks first, then the HyperFrames check
    notes: list[str]
    shown: list[Shown]
    seconds: float
    template: Template | None = None


def read_draft(draft: Draft) -> tuple[list[str], list[Shown], float, list[dict[str, str]]]:
    """Code's locks on a draft, without building it: (problems, texts shown, length in seconds, scenes)."""
    reader = _Reader()
    reader.feed(draft.scenes)
    reader.close()
    problems = list(dict.fromkeys(reader.problems))
    problems += css_problems(draft.styles)
    for pattern, why in _FORBIDDEN_JS:
        if pattern.search(draft.timeline):
            problems.append(f"timeline: {why}")
    for s in reader.shown:
        check = {"said": said_problem, "label": label_problem, "detail": detail_problem}.get(s.kind)
        if check and (problem := check(s.text)):
            problems.append(problem)
        if s.kind in ("text", "detail"):
            problems += [f'"{s.text}": {v.message}' for v in compliance.check_text(s.text)]
    if not reader.scenes:
        problems.append("there are no scenes")
    ends, starts = [], []
    for n, scene in enumerate(reader.scenes, start=1):
        try:
            start, length = float(scene.get("data-start", "")), float(scene.get("data-duration", ""))
        except ValueError:
            problems.append(f"scene {n}: data-start and data-duration must be seconds")
            continue
        if scene.get("data-track-index") not in ("2", "3", "4"):
            problems.append(f"scene {n}: data-track-index must be 2, 3 or 4 (alternate them; 5 and up are sound)")
        if not scene.get("id"):
            problems.append(f"scene {n}: give it an id (s{n}) so its timeline selectors are scoped to it")
        starts.append(start)
        ends.append(start + length)
        texts = [s.text for s in reader.shown if s.scene == n and s.kind in ("text", "said")]
        need = max((read_frames(t) for t in texts), default=0) / FPS + 0.5
        if texts and length < need:
            problems.append(f"scene {n} lasts {length:.2f} s; its longest text needs at least {need:.2f} s on screen "
                            f"(0.5 s + 0.3 s a word, plus the time it takes to arrive)")
    seconds = max(ends, default=0.0)
    if starts and min(starts) != 0:
        problems.append("the first scene must start at 0 (the hook is on screen from the first frame)")
    if not MIN_SECONDS <= seconds <= MAX_SECONDS:
        problems.append(f"the reel lasts {seconds:.1f} s; it must be {MIN_SECONDS} to {MAX_SECONDS} s")
    for n, sound in enumerate(draft.sfx, start=1):
        if sound.get("file") not in SFX:
            problems.append(f"sound {n}: {sound.get('file')} is not one of {', '.join(SFX)}")
        elif not 0 <= float(sound.get("at", -1)) < seconds:
            problems.append(f"sound {n} plays at {sound.get('at')} s, outside the reel")
    return problems, reader.shown, seconds, reader.scenes


def page_of(draft: Draft, seconds: float) -> str:
    audio = [f'      <audio id="bgm" class="clip" src="assets/bgm/track.mp3" data-start="0" data-duration="{seconds:.3f}" '
             f'data-track-index="5" data-volume="0.7" data-fade-out="1.6"></audio>']
    for n, sound in enumerate(draft.sfx):
        volume = min(max(float(sound.get("volume", 0.5)), 0.1), 0.8)
        audio.append(f'      <audio id="sfx{n + 1}" class="clip" src="assets/sfx/{sound["file"]}" '
                     f'data-start="{float(sound["at"]):.3f}" data-duration="{SFX[sound["file"]]}" '
                     f'data-track-index="{6 + n}" data-volume="{volume:.2f}"></audio>')
    page = BASE.read_text(encoding="utf-8")
    return (page.replace("__VARIABLES__", "[]").replace("__DURATION__", f"{seconds:.3f}")
                .replace("__STYLES__", draft.styles).replace("__SCENES__", draft.scenes)
                .replace("__AUDIO__", "\n".join(audio)).replace("__TIMELINES__", draft.timeline))


def write_project(draft: Draft, seconds: float, folder: Path, piece_id: str) -> Template:
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(COMPONENTS_DIR / "assets", folder / "assets")
    shutil.copy2(COMPONENTS_DIR / "hyperframes.json", folder / "hyperframes.json")
    (folder / "meta.json").write_text(json.dumps({"id": piece_id, "name": piece_id}, indent=2) + "\n", encoding="utf-8")
    (folder / "package.json").write_text(json.dumps({"name": piece_id, "private": True, "type": "module"}, indent=2)
                                         + "\n", encoding="utf-8")
    (folder / "index.html").write_text(page_of(draft, seconds), encoding="utf-8")
    return Template(id=piece_id, format="reel", folder=folder, scenes=0, description="A reel the editor designed.",
                    accepted_warnings=ACCEPTED_WARNINGS)


# ---------------------------------------------------------------- the HyperFrames side (swappable in tests)


@dataclass
class Film:
    """A quick draft of a whole reel: how long it is, when nothing moves, and a frame every few seconds."""

    seconds: float
    stills: list[tuple[float, float]]  # (from, for how long), each at least STILL_FROM
    frames: list[tuple[float, bytes]]


DRAFT_FPS = 10
FRAME_EVERY = 1.25
STILL_FROM = 0.7


def still_stretches(report: str, seconds: float) -> list[tuple[float, float]]:
    """FFmpeg's freezedetect output as (start, length). A stretch still running at the end has a start only."""
    starts = [float(x) for x in re.findall(r"freeze_start: ([0-9.]+)", report)]
    lengths = [float(x) for x in re.findall(r"freeze_duration: ([0-9.]+)", report)]
    lengths += [round(seconds - s, 2) for s in starts[len(lengths):]]
    return list(zip(starts, lengths, strict=False))


CLASH_CODES = {"content_overlap": "two texts run into each other", "text_occluded": "a text is covered by something"}
_EXCUSE = re.compile(r' data-layout-allow-(?:overlap|occlusion)(?:="[^"]*")?')


def clashes_in(report: dict) -> list[str]:
    """The collisions in a check report, one line for each pair of things, with the first moment it happens."""
    seen: dict[tuple, str] = {}
    for f in (report.get("layout") or {}).get("findings") or []:
        what = CLASH_CODES.get(f.get("code"))
        if what is None or f.get("severity") == "info":  # info: words sliding past each other for a frame or two
            continue
        one, other = (re.split(r"[ >]", str(f.get(k) or ""))[0] for k in ("selector", "containerSelector"))
        seen.setdefault((f["code"], one, other), f"at {float(f.get('time') or 0):.1f} s {what}: {one}" + (f" and {other}" if other else ""))
    return list(seen.values())


@dataclass
class Studio:
    """Runs the HyperFrames check on a built project, and takes frames of it."""

    command: str = "hyperframes"

    def check(self, template: Template) -> tuple[list[str], list[str]]:
        done = _run([*command_line(self.command), "check", ".", "--json", f"--safe-zone={SAFE_ZONE}"], template.folder, CHECK_TIMEOUT_S)
        try:
            report = json.loads(done.stdout)
        except json.JSONDecodeError:
            return [f"The check gave no report (exit {done.returncode})."], []
        if trouble := check_could_not_run(report):
            return [f"The check could not run its browser: {trouble}"], []
        return check_problems(report, template)

    def frames(self, template: Template, at: list[float], out: Path) -> list[tuple[float, bytes]]:
        out = Path(out).resolve()  # the CLI runs inside the project folder
        if out.exists():
            shutil.rmtree(out)
        times = ",".join(f"{t:.2f}" for t in at)
        _run([*command_line(self.command), "snapshot", ".", "--at", times, "--no-end", "--output", str(out)],
             template.folder, CHECK_TIMEOUT_S)
        pictures = []
        for t, png in zip(at, sorted(out.glob("frame-*.png")), strict=False):
            jpg = png.with_suffix(".jpg")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(png), "-vf", "scale=540:-2", "-q:v", "4", str(jpg)],
                           check=False, timeout=60)
            if jpg.is_file():
                pictures.append((t, jpg.read_bytes()))
        return pictures


    def clashes(self, template: Template, out: Path) -> list[str]:
        """Things that run into each other, looked for at every start and end of every movement (the ordinary check looks
        at nine moments). On a copy without the page's own excuses for overlapping. Empty when it could not look."""
        out = Path(out).resolve()
        shutil.rmtree(out, ignore_errors=True)
        shutil.copytree(template.folder, out, ignore=shutil.ignore_patterns(".hyperframes", "*.mp3"))
        page = out / "index.html"
        page.write_text(_EXCUSE.sub("", page.read_text(encoding="utf-8")), encoding="utf-8")
        try:
            done = _run([*command_line(self.command), "check", ".", "--json", f"--safe-zone={SAFE_ZONE}", "--at-transitions",
                         "--no-contrast", "--no-craft", "--max-issues=300"], out, CHECK_TIMEOUT_S)
            return clashes_in(json.loads(done.stdout))
        except (RenderError, json.JSONDecodeError):
            return []

    def film(self, template: Template, out: Path) -> Film | None:
        """The whole reel, drafted small and fast. None when it could not be made."""
        out = Path(out).resolve()
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True, exist_ok=True)
        video = out / "draft.mp4"
        try:
            _run([*command_line(self.command), "render", ".", "--output", str(video), "--quality", "draft", "--fps", str(DRAFT_FPS),
                  "--workers", "2"], template.folder, CHECK_TIMEOUT_S)
        except RenderError:  # a slow or crashed draft is no reason to lose a finished reel
            return None
        if not video.is_file():
            return None
        try:
            watched = subprocess.run(
                ["ffmpeg", "-hide_banner", "-i", str(video), "-an", "-vf", f"scale=270:-2,freezedetect=n=-55dB:d={STILL_FROM}",
                 "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"fps=1/{FRAME_EVERY}:round=up,scale=360:-2",
                            "-q:v", "4", str(out / "at-%03d.jpg")], check=False, timeout=120)
        except (OSError, subprocess.TimeoutExpired):
            return None
        found = re.search(r"Duration: (\d+):(\d+):([0-9.]+)", watched.stderr)
        if watched.returncode or not found:
            return None
        seconds = int(found[1]) * 3600 + int(found[2]) * 60 + float(found[3])
        frames = [(round(n * FRAME_EVERY, 1), jpg.read_bytes()) for n, jpg in enumerate(sorted(out.glob("at-*.jpg")))]
        return Film(seconds, still_stretches(watched.stderr, seconds), frames)


# ---------------------------------------------------------------- the agent


def _system(kb: KnowledgeBase) -> str:
    sentences = "\n".join(f"- {s}" for s in SENTENCES)
    return f"""You are the video editor for Brin Front Desk, a virtual assistant that answers a med spa's phone. You
design one 9:16 social reel (1080x1920, 30 fps, watched mostly muted) for an idea none of the fixed templates fits,
the way the hand-made reels were designed with the /brag workflow: plan the story, earn the first two seconds, show the
real product, give every line time to be read, then build, look at real frames, and fix what you see. The audience is
owners and front desk managers of single-location US med spas; the goal is that they try the live demo.

Follow the blueprint below. Where it says the product's words are "filled by code", here you write them yourself in a
data-said element and code checks them word for word.

# How you work
1. Plan in a few lines (the rubric, the hook, the scenes, how long each holds), then call write_reel with the whole
   reel. Code builds it into the series' page and runs its locks and the HyperFrames check, and tells you every
   problem.
2. Call look with the moments worth seeing (each scene once its text has settled, and the cuts). Judge the frames as a
   picky designer would: hierarchy, balance, empty space, type size on a phone, overlaps, anything clipped, whether
   the hook stops a thumb. Fix with write_reel (send only the parts you change).
3. When it is clean and you would post it, call finish with the captions. If the gate finds problems, fix them.
You have at most {Limits.turns} turns, {Limits.builds} builds and {Limits.looks} looks. Spend them on quality, not on
small talk. Each answer is cut off at about 12,000 words of output: keep the plan to a few lines and the CSS lean, and
if the reel is large, send styles and scenes in the first build and the timeline in the next. An answer that is cut
off is lost.

# What you write (code does the rest)
- styles: CSS for your scenes. Scope every rule to a scene id (#s1 .title). Use the series' tokens (var(--ground),
  var(--ink), var(--ink-2), var(--ink-3), var(--line), var(--card), var(--bubble), var(--accent), var(--link),
  var(--button), var(--good), var(--accent-wash), var(--lockup-text)) or these exact colours: {", ".join(sorted(PALETTE))}
  (rgba() of them is fine). Faces: "Fraunces" (serif, the big lines) and "Geist" (everything else). Nothing loaded.
- scenes: the scenes' HTML, one after another. Each top-level element is
  <div id="s1" class="clip scene" data-start="0" data-duration="4.2" data-track-index="2" data-hold> ... </div>.
  The first starts at 0; each next one starts as the one before begins to leave (overlap by its exit, about 0.33 s);
  alternate data-track-index 2 and 3. The reel lasts {MIN_SECONDS} to {MAX_SECONDS} s.
- timeline: JavaScript that adds tweens to the paused GSAP timeline `tl` already on the page, with absolute times in
  seconds (frames are F = 1/30 s). The page's helpers: write(sel, at), unwrite(sel, at), bar(sel, at), grow(sel, at),
  land(sel, at), lift(sel, at), press(sel, at), hide(sel), text(id), clock24(said). Any GSAP you like besides. Never
  write text from the timeline, no timers, clocks or randomness, no template literals.
- sfx: the accents, [{{"file", "at" (seconds), "volume" (0.1 to 0.8)}}], from: {", ".join(SFX)}. The calm piano bed
  plays under the whole reel already. A few soft accents on entrances and presses; restraint.

# Design direction (this wins over the example reel's sizes, which read as small and empty on a phone)
Keep the theme: the cream ground, the ink, the brand gradient as an accent, Fraunces and Geist. Change the scale:
- Fill the safe box (x 120 to 888, y 288 to 1248). A scene that uses a third of it looks unfinished. Product UI is drawn
  big: a bubble's text at 44 px or more, a screen's title at 64 px or more, cards the full 768 px wide.
- One thing per shot. Never a chat thread scrolling inside a small card: give each message its own shot, the bubble
  large, and cut or push to the next. A product screen is shown up close: crop into the part that matters (the request
  card, the Approve button) rather than the whole page.
- Cuts every 1.5 to 4 s where the words allow; each text still holds for its reading time, so a long product sentence
  gets its own longer shot. A scene may hold several shots, as long as its data-duration covers them.
- Motion with intent: push-ins (scale 1 to 1.04 over a shot) on product UI, a press with a ripple, a bubble arriving
  from its side, a word or two of a big line picked out in the gradient. No idle wobble.
- The frame never looks empty: decoration with no text (soft gradient shapes, a large faded mark, a big call icon
  drawn in CSS) may reach past the safe box to the frame's edges. Text never leaves the safe box.
- Type floor 28 px only for small labels; anything a viewer must read at a glance is 44 px or more.

# Every text sits in exactly one marked element
- data-text: your own words (a hook, a caption line, a caller's words, a closing line). Every one is repeated in each
  caption and checked against the rules.
- data-said: words the product says or shows (the line speaking, a fixed sentence on its screen). Only these, word for
  word: a time in a sentence only where it shows a time:
{sentences}
  - the booking offer: "{OFFER_SHAPE}" (times like "10:30 AM" in order, a real date for that weekday)
  - an accepted answer: "{ACCEPTED_SHAPE}"
- data-label: a label on the product's screens, only: {", ".join(sorted(UI_LABELS))}; or "Asked for: <weekday> <date>
  at <time>".
- data-detail: a small made-up detail of a screen (at most 3 words): a time, a first name and initial, a 555 number.
Split a marked element's words into spans for kinetic type if you like (the mark stays on the outer element). Nothing
else may contain text. Product screens are drawn as the components and the example reel draw them.

# The series' page (yours goes into __STYLES__, __SCENES__, __TIMELINES__; code fills the rest)
{BASE.read_text(encoding="utf-8")}

# A hand-made reel in this series, for the look, the motion and the craft (its text came from variables; yours is
# written in place)
{EXAMPLE.read_text(encoding="utf-8")}

# The blueprint
{BLUEPRINT.read_text(encoding="utf-8")}

# Brand
{_section(kb, 'Brand')}

# Do not say
{_section(kb, 'Do Not Say')}

{_product_facts(kb)}"""


TOOLS = [
    {
        "name": "write_reel",
        "description": "Build the reel from your parts (send only the parts you change after the first build). Returns "
                       "code's locks and the HyperFrames check: every problem, or that it is clean.",
        "input_schema": {
            "type": "object",
            "properties": {
                "styles": {"type": "string"},
                "scenes": {"type": "string"},
                "timeline": {"type": "string"},
                "sfx": {"type": "array", "items": {"type": "object", "properties": {
                    "file": {"type": "string"}, "at": {"type": "number"}, "volume": {"type": "number"}},
                    "required": ["file", "at", "volume"]}},
            },
        },
    },
    {
        "name": "look",
        "description": "Frames of the last clean build at these moments (seconds), as pictures, to judge the design.",
        "input_schema": {"type": "object", "properties": {"at": {"type": "array", "items": {"type": "number"},
                                                                 "minItems": 1, "maxItems": Limits.frames_per_look}},
                         "required": ["at"]},
    },
    {
        "name": "finish",
        "description": "Hand the reel over with its captions. Runs the gate (caption rules, every text shown repeated, "
                       "the compliance rules, the review); returns the problems, or ends the work when it passes.",
        "input_schema": {"type": "object", "properties": {"captions": {
            "type": "object", "properties": {p: {"type": "string"} for p in cap.PLATFORMS},
            "required": list(cap.PLATFORMS)}}, "required": ["captions"]},
    },
]


def first_prompt(kb: KnowledgeBase, idea: Idea, today: date) -> str:
    parts = [
        f"Today is {today:%A} {today.day} {today:%B %Y} ({zone().key}). Any date shown is in the coming weeks.",
        f"The idea marketing picked:\n{_idea_block(idea)}",
        *([block] if (block := _pain_point_block(kb, idea.stream)) else []),
        f"The product's refusal lines (what the line says when a question trips a gate):\n{_lines_block()}",
        "Captions: one per platform. Each repeats, word for word and in order, every data-text and data-said text the "
        "reel shows, then the call to action and the link text. LinkedIn may be longer; Instagram ends with a few "
        "relevant hashtags and says \"link in bio\" and shows the on-screen link text (brinfrontdesk.com/demo); Facebook "
        "is plain and short. In Facebook and LinkedIn write {link} exactly once where the demo link goes (code puts the "
        "tracked link there) and no web address. Quote only texts shown on screen. No caption line may start with a "
        "single word followed by a colon. The end card shows brinfrontdesk.com/demo as data-text.",
        "Design the reel.",
    ]
    return "\n\n".join(parts)


@dataclass
class EditorOutcome:
    status: str  # passed or failed
    template: Template | None = None
    draft: Draft = field(default_factory=Draft)
    shown: list[Shown] = field(default_factory=list)
    captions: dict[str, str] = field(default_factory=dict)  # as written, {link} in place
    final: dict[str, str] = field(default_factory=dict)  # finished, links in
    seconds: float = 0.0
    notes: list[str] = field(default_factory=list)
    reason: str = ""
    turns: int = 0
    log: list[str] = field(default_factory=list)  # the agent's own words, turn by turn


def caption_texts(shown: list[Shown]) -> list[str]:
    """What every caption must repeat: the reel's own words and the product's sentences, in order."""
    return [s.text for s in shown if s.kind in ("text", "said")]


def _dump(block: Any) -> dict:
    if isinstance(block, dict):
        return block
    if hasattr(block, "model_dump"):  # the SDK's blocks
        return block.model_dump(exclude_none=True)
    return {k: v for k, v in vars(block).items() if v is not None}


def _cached(messages: list[dict]) -> list[dict]:
    """The conversation with one cache breakpoint on its last block, so each turn reads the turns before from cache."""
    out = copy.deepcopy(messages)
    content = out[-1]["content"]
    if isinstance(content, str):
        out[-1]["content"] = content = [{"type": "text", "text": content}]
    content[-1]["cache_control"] = {"type": "ephemeral"}
    return out


def edit_reel(claude: Claude, kb: KnowledgeBase, idea: Idea, links: dict[str, str], folder: Path,
              studio: Studio | None = None, limits: Limits | None = None, alive: Callable[[], None] = lambda: None,
              today: date | None = None, piece_id: str = "editor") -> EditorOutcome:
    """Let the agent design the reel in folder (folder/build-N/ is each build; folder/look/N/ the frames it looked at)."""
    studio, limits = studio or Studio(), limits or Limits()
    today = today or date.today()
    folder = Path(folder).resolve()
    system = [{"type": "text", "text": _system(kb), "cache_control": {"type": "ephemeral"}}]
    messages: list[dict] = [{"role": "user", "content": first_prompt(kb, idea, today)}]
    draft, built, builds, looks = Draft(), None, 0, 0
    notes: list[str] = []
    out = EditorOutcome("failed", notes=notes)

    def build(parts: dict) -> str:
        nonlocal draft, built, builds
        if builds >= limits.builds:
            return f"No builds left ({limits.builds} used). Finish with what you have, or stop."
        builds += 1
        draft = Draft(**{**draft.__dict__, **{k: v for k, v in parts.items() if k in Draft.__dataclass_fields__}})
        problems, shown, seconds, _ = read_draft(draft)
        template, check_notes = None, []
        if not problems:
            # A folder per build: on Windows the last check's browser may still hold the one before.
            template = write_project(draft, seconds, folder / f"build-{builds}", piece_id)
            check, check_notes = studio.check(template)
            problems = check
        built = Built(problems, check_notes, shown, seconds, template if not problems else None)
        notes.append(f"Build {builds}: {len(problems)} problem(s), {seconds:.1f} s.")
        if problems:
            return "Not clean. Fix every problem:\n" + "\n".join(f"- {p}" for p in problems)
        warn = ("\nWarnings worth a look:\n" + "\n".join(f"- {n}" for n in check_notes)) if check_notes else ""
        listed = "\n".join(f"- [{s.kind}, scene {s.scene}] {s.text}" for s in shown)
        return f"Clean: {seconds:.2f} s. On screen, in order:\n{listed}{warn}\nLook at it before you finish."

    def look(at: list[float]) -> list[dict]:
        nonlocal looks
        if built is None or built.template is None:
            return [{"type": "text", "text": "Nothing clean to look at yet: build until it is clean first."}]
        if looks >= limits.looks:
            return [{"type": "text", "text": f"No looks left ({limits.looks} used)."}]
        looks += 1
        times = [min(max(float(t), 0.0), built.seconds - 0.05) for t in at][:limits.frames_per_look]
        content: list[dict] = []
        for t, picture in studio.frames(built.template, times, folder / "look" / str(looks)):
            content.append({"type": "text", "text": f"At {t:.2f} s:"})
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                        "data": base64.b64encode(picture).decode()}})
        return content or [{"type": "text", "text": "No frames came back."}]

    def finish(captions: dict) -> tuple[str, bool]:
        if built is None or built.template is None:
            return "The reel is not clean yet: build until it is clean, then finish.", False
        written = {p: _tidy(str(captions.get(p, ""))) for p in cap.PLATFORMS}
        final = cap.fill_links(written, links)
        problems = cap.draft_problems(written) or cap.final_problems(final, caption_texts(built.shown), list(SENTENCES))
        if not problems:
            alive()
            verdict = claude.structured(step="content.review", model=OPUS, system=REVIEW_SYSTEM,
                                        prompt=review_prompt(kb, [s.text for s in built.shown], final),
                                        schema=REVIEW_SCHEMA, effort=REVIEW_EFFORT)
            problems = [str(p) for p in verdict.get("problems") or [] if str(p).strip()]
            if verdict.get("passes") is not True and not problems:
                problems = ["The reviewer failed it without a reason."]
        if problems:
            notes.append("Gate: " + "; ".join(problems))
            return "The gate found problems. Fix them (in the reel or the captions) and finish again:\n" + \
                "\n".join(f"- {p}" for p in problems), False
        out.status, out.template, out.draft, out.shown = "passed", built.template, draft, built.shown
        out.captions, out.final, out.seconds = written, final, built.seconds
        return "Passed. The reel is handed over.", True

    for turn in range(1, limits.turns + 1):
        out.turns = turn
        if float(claude.spent) >= limits.ceiling_usd:
            out.reason = f"Stopped at the spend ceiling (${limits.ceiling_usd:.2f}) after {turn - 1} turns."
            break
        alive()
        response = claude.create(step="content.editor", model=OPUS, max_tokens=16000, system=system, tools=TOOLS,
                                 messages=_cached(messages), output_config={"effort": "high"})
        content = [_dump(b) for b in _field(response, "content", []) or []]
        stop = _field(response, "stop_reason")
        if stop == "max_tokens":
            notes.append(f"Turn {turn}: cut off at max_tokens.")
            text = "Your last answer was cut off before it was complete. Send smaller pieces (only the parts you change)."
            last = messages[-1]["content"]
            messages[-1]["content"] = (last if isinstance(last, list) else [{"type": "text", "text": last}]) + \
                [{"type": "text", "text": text}]
            continue
        messages.append({"role": "assistant", "content": content})
        said = " ".join(b.get("text", "") for b in content if b.get("type") == "text").strip()
        tools = ", ".join(b.get("name", "") for b in content if b.get("type") == "tool_use")
        out.log.append(f"Turn {turn} (${float(claude.spent):.2f}) [{tools or 'no tool'}] {said}")
        calls = [b for b in content if b.get("type") == "tool_use"]
        if not calls:
            messages.append({"role": "user", "content": "Keep going: build, look, and finish with the captions."})
            continue
        results, done = [], False
        for call in calls:
            name, given = call.get("name"), call.get("input") or {}
            if name == "write_reel":
                result: Any = build(given)
            elif name == "look":
                result = look(list(given.get("at") or []))
            elif name == "finish":
                result, done = finish(given.get("captions") or {})
            else:
                result = f"No such tool: {name}."
            results.append({"type": "tool_result", "tool_use_id": call.get("id"), "content": result})
        messages.append({"role": "user", "content": results})
        if done:
            out.notes.append(f"Passed after {turn} turns, {builds} builds, {looks} looks (${float(claude.spent):.2f}).")
            return out
    if not out.reason:
        out.reason = f"Not finished within {limits.turns} turns ({builds} builds, {looks} looks)."
    notes.append(out.reason)
    return out

