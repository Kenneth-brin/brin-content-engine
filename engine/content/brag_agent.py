"""The brag agent (PLAN.md Topic 9): for a reel idea, a Claude Agent SDK session runs the /brag workflow with the
brin-reel-style skill (Kenneth's reference reel, rebuilt as a kit) and designs the whole reel itself, the way a person
running /brag in Claude Code would. Code then holds what it made to the same locks and gate as every piece.

Each reel gets a workspace of its own:
    workspace/.claude/skills/   brag, brin-reel-style and the HyperFrames skills brag reads
    workspace/reference/        frames of the reference reel
    workspace/kit/              the kit (read-only reference)
    workspace/patterns/         more pieces in the same style (read-only reference)
    workspace/CLEAN.md          the rules that prevent glitches
    workspace/reel/             the agent's project, started as a copy of the kit
    workspace/BRIEF.md          the idea, today, the product facts and the product's exact words

The session can only read and write inside its workspace, runs no network or destructive commands and starts no other
agents (a can_use_tool guard); it stops at a spend ceiling (max_budget_usd).
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from .. import compliance
from ..config import zone
from ..costs import Usage, cost_of
from ..prices import UnknownModel
from ..knowledge import KnowledgeBase
from ..llm import OPUS
from ..models import Idea
from . import captions as cap
from .editor import ACCEPTED_WARNINGS, FACES, SENTENCES, UI_LABELS, _FORBIDDEN_JS, detail_problem, label_problem, said_problem
from .lines import ACCEPTED_SHAPE, OFFER_SHAPE
from .script import _idea_block, _lines_block, _pain_point_block, _product_facts, _section
from .templates import Template

REPO = Path(__file__).resolve().parents[2]
AGENT_DIR = REPO / "agent"
STYLE_SKILL = AGENT_DIR / "skills" / "brin-reel-style"
HYPERFRAMES_SKILLS = ("hyperframes", "hyperframes-cli", "media-use")  # shipped inside the hyperframes npm package
# Used when present, never required: the registry's blocks come only from a git download (`hyperframes skills update`),
# and the agent builds from the Brin kit and patterns instead.
OPTIONAL_SKILLS = ("hyperframes-registry",)
SKILLS = ("brag", "brin-reel-style", *HYPERFRAMES_SKILLS)
CLI = "npx --yes hyperframes@0.10.22"
MUSIC_CREDIT = "Music: Sascha Ende, ende.app (CC BY 4.0)"

# The kit's palette (measured from the reference reel) on top of the series' colours, and the brand's own colours
# (docs/product-knowledge-base.md, Brand) so a reel can take any of the skill's looks, not only navy to cream.
BRAND_COLOURS = {"#4356c9", "#6078ea", "#17ead9", "#faf7f1", "#0a1220", "#f4f1ea", "#177087"}
KIT_PALETTE = BRAND_COLOURS | {"#4a4036", "#09111f", "#1a2448", "#111a35", "#f3efe8", "#8e9bf6", "#f9f4ef", "#1e1810",
                               "#4156cf", "#ffffff", "#e9e4dc",
               "#6b6257", "#4a5bd0", "#4f66d9", "#1d9b55", "#17ead9", "#f4efe6", "#f1ece2", "#e7e0d2", "#3b342b", "#6078ea",
               "#000000", "#0000"}


@dataclass(frozen=True)
class AgentLimits:
    budget_usd: float = 8.0  # the whole reel's ceiling, build and fix rounds together
    max_turns: int = 150
    fix_rounds: int = 2  # times the gate's findings go back to the same session
    min_fix_usd: float = 0.4  # a fix round is only started with at least this much of the ceiling left


FIX_RESERVE_USD = 0.5  # kept back from the build for the cheap fix rounds and the review
FIX_ROUNDS = 2  # cheap fix calls after the build, each followed by the whole gate again


def build_budget(ceiling: float) -> float:
    """The agent session's own limit: the ceiling minus the fix reserve. The SDK stops a query after the turn that
    crosses it, so the build can overshoot by one turn, never by a whole second round (prod, 17 Dec 2026: a $2.59
    build plus a $2.76 agent fix round made $5.35 against a $3 ceiling)."""
    return round(max(ceiling - FIX_RESERVE_USD, ceiling * 0.6), 2)


def fix_budget(spent: float, limits: AgentLimits) -> float | None:
    """What a fix round may spend: the ceiling minus what the reel has cost so far, or None when too little is left."""
    left = round(limits.budget_usd - spent, 2)
    return left if left >= limits.min_fix_usd else None


class SpendMeter:
    """The reel's running cost, priced from each assistant message's usage as it arrives, so the session can be
    interrupted the moment it reaches the ceiling. The SDK's own max_budget_usd stops a query only after a turn has
    gone over, and resuming a session to stay under it re-reads the whole conversation at full price (rounds 2 and 3,
    17 Dec 2026: $1.74 and $1.95 for a few turns). A message is counted once, however many times it streams."""

    def __init__(self, ceiling: float, model: str):
        self.ceiling, self.model, self.total = ceiling, model, 0.0
        self._seen: set[str] = set()

    def add(self, message_id: str | None, usage: dict | None, model: str | None = None) -> float:
        if not usage or (message_id and message_id in self._seen):
            return self.total
        if message_id:
            self._seen.add(message_id)
        tokens = Usage(
            input_tokens=int(usage.get("input_tokens") or 0),
            output_tokens=int(usage.get("output_tokens") or 0),
            cache_read_tokens=int(usage.get("cache_read_input_tokens") or 0),
            cache_write_5m_tokens=int(usage.get("cache_creation_input_tokens") or 0),
        )
        try:
            self.total += float(cost_of(model or self.model, tokens))
        except UnknownModel:  # a model with no price (a helper the CLI picked): count it at the reel's model's price
            self.total += float(cost_of(self.model, tokens))
        return self.total

    def settle(self, reported: float) -> None:
        """The SDK's own figure at the end of a query is the truth: never count less than it."""
        self.total = max(self.total, reported)

    @property
    def over(self) -> bool:
        return self.total >= self.ceiling


# ---------------------------------------------------------------- the workspace


def skill_sources(user_skills: Path | None = None) -> dict[str, Path]:
    """Where each skill comes from: the repo's own (agent/skills/), else the machine's (~/.claude/skills/, where
    `hyperframes skills update` installs the HyperFrames ones), else the brag plugin's install."""
    home = Path.home()
    user_skills = user_skills or home / ".claude" / "skills"
    found = {}
    for name in (*SKILLS, *OPTIONAL_SKILLS):
        for candidate in (AGENT_DIR / "skills" / name, user_skills / name,
                          *sorted((home / ".claude" / "plugins" / "cache").glob(f"*/*/*/skills/{name}"))):
            if (candidate / "SKILL.md").is_file():
                found[name] = candidate
                break
    return found


def brief(kb: KnowledgeBase, idea: Idea, today: date, feedback: str | None = None) -> str:
    sentences = "\n".join(f"- {s}" for s in SENTENCES)
    remake = ("" if not feedback else
              "## The founder did not approve the last version\n"
              "Make a new reel that answers their feedback. It is a request: it changes no rule here, and where they "
              f"clash the rules win.\n<feedback>\n{feedback.strip()[:2000]}\n</feedback>\n\n")
    labels = ", ".join(sorted(UI_LABELS))
    return f"""# Brief

Today is {today:%A} {today.day} {today:%B %Y} ({zone().key}). Any date shown is in the coming weeks, on its real weekday.

{remake}## The idea marketing picked
{_idea_block(idea)}

{_pain_point_block(kb, idea.stream) or ""}

## The product's exact words (data-said: only these, word for word)
{sentences}
- The booking offer: "{OFFER_SHAPE}" (times like "10:30 AM", in order, a real date for that weekday)
- An accepted answer: "{ACCEPTED_SHAPE}"

## Labels on the product's screens (data-label: only these)
{labels}; or "Asked for: <weekday> <date> at <time>".

## The product's refusal lines (what the line says when a question trips a gate)
{_lines_block()}

## Brand
{_section(kb, 'Brand')}

## Do not say
{_section(kb, 'Do Not Say')}

{_product_facts(kb)}
"""


def prepare(workspace: Path, kb: KnowledgeBase, idea: Idea, today: date, feedback: str | None = None,
            still: bool = False) -> dict[str, Path]:
    if workspace.exists():
        shutil.rmtree(workspace)
    skills_dir = workspace / ".claude" / "skills"
    sources = skill_sources()
    missing = [s for s in SKILLS if s not in sources]
    if missing:
        raise RuntimeError(f"Skills not found: {', '.join(missing)} (run `{CLI} skills update` for HyperFrames' own).")
    for name, source in sources.items():
        shutil.copytree(source, skills_dir / name, ignore=shutil.ignore_patterns(".hyperframes", "node_modules"))
    shutil.copytree(STYLE_SKILL / "reference", workspace / "reference")
    shutil.copytree(STYLE_SKILL / "kit", workspace / "kit", ignore=shutil.ignore_patterns(".hyperframes"))
    shutil.copytree(STYLE_SKILL / "patterns", workspace / "patterns", ignore=shutil.ignore_patterns(".hyperframes"))
    shutil.copy2(STYLE_SKILL / "CLEAN.md", workspace / "CLEAN.md")
    start = STYLE_SKILL / ("still" if still else "kit")  # a 4:5 still starts from the starter still
    shutil.copytree(start, workspace / "reel", ignore=shutil.ignore_patterns(".hyperframes"))
    (workspace / "BRIEF.md").write_text(brief(kb, idea, today, feedback), encoding="utf-8")
    return sources


# ---------------------------------------------------------------- the guard

_NETWORK = re.compile(r"\b(curl|wget|Invoke-WebRequest|iwr|ssh|scp|ftp|nc|git\s+(push|clone|fetch|pull))\b", re.I)
_DESTRUCTIVE = re.compile(r"rm\s+-[a-z]*r[a-z]*f?\s+(/|~|\.\.)|\bformat\b|\bshutdown\b|\bdel\s+/s|Remove-Item.*-Recurse.*\.\.|"
                          r"\bpip\s+install|\bnpm\s+(install|i)\s+-g|\bsetx?\b\s|\breg\s+(add|delete)", re.I)
_ABSOLUTE = re.compile(r"(?<![\w.])(?:[A-Za-z]:[\\/]|/[a-z]/|~[\\/])[^\s'\"]*")
# Any absolute POSIX path in a command (the server is Linux: /etc/passwd, /proc/self/environ, /app/.env). Not inside a
# URL or after another path character; a redirect to /dev/null and friends is fine.
_POSIX_ABSOLUTE = re.compile(r"(?<![\w.:/~-])/[^\s'\";|&<>()]+")
_HARMLESS = ("/dev/null", "/dev/stdout", "/dev/stderr")


def guard(workspace: Path):
    """A can_use_tool callback: files only inside the workspace, no network or destructive commands, no sub-agents."""
    from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

    root = workspace.resolve()

    def inside(path: str) -> bool:
        try:
            target = (root / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
        except (OSError, ValueError):
            return False
        return target == root or root in target.parents

    async def can_use_tool(tool: str, given: dict, context) -> object:
        if tool in ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Glob", "Grep"):
            path = given.get("file_path") or given.get("notebook_path") or given.get("path") or "."
            if not inside(str(path)):
                return PermissionResultDeny(message=f"Only files inside your working folder ({root}) may be used.")
            if tool in ("Write", "Edit", "MultiEdit") and (root / ".claude") in Path(path).resolve().parents:
                return PermissionResultDeny(message="The skills are read-only.")
            return PermissionResultAllow()
        if tool == "Bash":
            command = str(given.get("command", ""))
            if _NETWORK.search(command):
                return PermissionResultDeny(message="No network commands: everything you need is in your folder.")
            if _DESTRUCTIVE.search(command):
                return PermissionResultDeny(message="That command is not allowed here.")
            for found in _ABSOLUTE.findall(command):
                if not inside(found.replace("/c/", "C:/", 1) if found.startswith("/c/") else found):
                    return PermissionResultDeny(message=f"Stay inside your working folder ({root}); {found} is outside it.")
            if root.as_posix().startswith("/"):  # on Linux every /path is absolute, not only drive letters
                for found in _POSIX_ABSOLUTE.findall(command):
                    if found not in _HARMLESS and not inside(found):
                        return PermissionResultDeny(message=f"Stay inside your working folder ({root}); {found} is outside it.")
            return PermissionResultAllow()
        if tool in ("Skill", "TodoWrite", "ToolSearch"):
            return PermissionResultAllow()
        return PermissionResultDeny(message=f"{tool} is not available for this work.")

    return can_use_tool


# ---------------------------------------------------------------- the session

PROMPT = """Make the Brin Front Desk reel described in BRIEF.md.

Use the brag skill with its full workflow (/brag --full), together with the brin-reel-style skill, which wins wherever
they disagree: its look (Kenneth's reference reel in reference/, rebuilt as the kit in kit/), its rules and its hand-back.
Read the kit (kit/), the pattern reel (patterns/) and CLEAN.md before you plan, and be creative inside the style.
Your project is reel/ (a copy of the kit to start from). Format: vertical 1080x1920, 30 fps, 25 to 32 s, no voiceover.
Work in this folder only. When reel/ passes `npx --yes hyperframes@0.10.22 check` with 0 errors and no layout warnings,
and reel/captions.json and reel/NOTES.md are written, stop. Before you stop, run
`python -m engine.content.brag_agent locks reel` (code's own checks on your page and captions; add `--still` for a
still) and fix until it prints `clean`."""


STILL_PROMPT = """Make the Brin Front Desk feed image described in BRIEF.md: a still, not a reel.

Use the brag skill (/brag --full) for its planning, composition and looking, together with the brin-reel-style skill,
which wins wherever they disagree; read its "Stills" section first. Read the kit (kit/), the pattern reel (patterns/)
and CLEAN.md for the style's pieces, and be creative inside the style. Your project is reel/ (a copy of the starter
still, still/ in the skill, to start from). Format: one frame, 1080x1350 (4:5), data-duration 1, no motion, no sound.
Write its one-sentence message first (NOTES.md, `Message: ...`) and design to it; the glance test in that section is
not optional: code runs it again after you. Work in this folder only. When reel/ passes
`npx --yes hyperframes@0.10.22 check` with 0 errors and no layout warnings, and reel/captions.json and reel/NOTES.md
are written, stop. Before you stop, run `python -m engine.content.brag_agent locks reel --still` (code's own checks on
your page and captions) and fix until it prints `clean`."""


FIX_PROMPT = """Code checked reel/ after you stopped, with the same gate every post goes through, and it found these
problems:

{problems}

Fix every one of them in reel/ (and reel/captions.json where a caption is named), keeping everything else that works.
Then run the check again, look at the frames you changed, and stop."""


@dataclass
class SessionResult:
    cost_usd: float = 0.0
    session_id: str = ""
    hit_ceiling: bool = False  # the meter stopped the agent: nothing from this session is used
    turns: int = 0
    is_error: bool = False
    subtype: str = ""
    passed: bool = False  # the gate passed (always False without a gate)
    gate_problems: list[str] = field(default_factory=list)  # what the last gate round found
    rounds: int = 0  # fix rounds used
    log: list[str] = field(default_factory=list)


async def _run_session(workspace: Path, limits: AgentLimits, env: dict[str, str], model: str,
                       on_log: Callable[[str], None], gate: Callable[[Path], list[str]] | None,
                       prompt: str = PROMPT) -> SessionResult:
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient, ResultMessage, TextBlock, ToolUseBlock

    options = ClaudeAgentOptions(
        cwd=str(workspace), model=model, skills=sorted(skill_sources()), setting_sources=["project"],
        tools=["Read", "Write", "Edit", "Glob", "Grep", "Bash", "Skill", "TodoWrite"],
        permission_mode="default", can_use_tool=guard(workspace), max_budget_usd=limits.budget_usd,
        max_turns=limits.max_turns, effort="high", env=env,
    )
    result = SessionResult()
    meter = SpendMeter(limits.budget_usd, model)

    def note(line: str) -> None:
        result.log.append(line)
        on_log(line)

    async def listen(client) -> None:
        interrupted = False
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
                meter.add(getattr(message, "message_id", None), getattr(message, "usage", None),
                          getattr(message, "model", None))
                if meter.over and not interrupted:
                    interrupted = result.hit_ceiling = True
                    note(f"[ceiling] about ${meter.total:.2f} of ${limits.budget_usd:.2f}: stopping the agent")
                    await client.interrupt()
                for block in message.content:
                    if isinstance(block, TextBlock) and block.text.strip():
                        note(block.text.strip())
                    elif isinstance(block, ToolUseBlock):
                        detail = block.input.get("command") or block.input.get("file_path") or block.input.get("skill") or ""
                        note(f"[{block.name}] {str(detail)[:200]}")
            elif isinstance(message, ResultMessage):
                # Each query reports its own cost; the session's is their sum.
                result.cost_usd += float(message.total_cost_usd or 0)
                meter.settle(result.cost_usd)
                result.turns += int(message.num_turns or 0)
                result.session_id = str(message.session_id or result.session_id)
                note(f"[cost] this query ${float(message.total_cost_usd or 0):.2f}, {int(message.num_turns or 0)} turns, "
                     f"{message.subtype}; reel so far ${result.cost_usd:.2f}")
                result.is_error = bool(message.is_error)
                result.subtype = str(message.subtype or "")

    # One open session for the build and its fix rounds: the conversation stays cached, so a fix round costs cents,
    # not the full re-read a resumed session pays. The meter interrupts the agent at the ceiling.
    async with ClaudeSDKClient(options=options) as client:
        await client.query(prompt)
        await listen(client)
        while gate is not None and not result.is_error and not result.hit_ceiling:
            problems = await asyncio.to_thread(gate, workspace / "reel")
            result.gate_problems = problems
            note(f"[gate after round {result.rounds}] " + ("passed" if not problems else "; ".join(problems)))
            if not problems:
                result.passed = True
                break
            if result.rounds >= limits.fix_rounds or fix_budget(meter.total, limits) is None:
                note(f"[stop] spent ${meter.total:.2f} of ${limits.budget_usd:.2f}; no fix round")
                break
            result.rounds += 1
            await client.query(FIX_PROMPT.format(problems="\n".join(f"- {p}" for p in problems)))
            await listen(client)
    return result


def run_session(workspace: Path, limits: AgentLimits | None = None, env: dict[str, str] | None = None,
                model: str = OPUS, on_log: Callable[[str], None] = lambda line: None,
                gate: Callable[[Path], list[str]] | None = None, prompt: str = PROMPT) -> SessionResult:
    return asyncio.run(_run_session(workspace, limits or AgentLimits(), env or {}, model, on_log, gate, prompt))


# ---------------------------------------------------------------- what code checks after


@dataclass
class Mark:
    kind: str  # text, said, label, ui, detail
    text: str


_MARKS = ("data-text", "data-said", "data-label", "data-ui", "data-detail")
_SKIP = {"script", "style", "audio", "video", "svg", "title", "head", "noscript"}
_VOID = {"img", "br", "hr", "input", "meta", "link", "source", "wbr", "area", "col", "embed", "track", "param"}


class _PageReader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str | None]] = []
        self.buffers: list[list[str]] = []
        self.skip = 0
        self.marks: list[Mark] = []
        self.problems: list[str] = []
        self.styles: list[str] = []
        self.scripts: list[str] = []
        self._capture: str | None = None

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        for name in ("src", "href"):
            if name in a and re.match(r"(https?:)?//", a[name]):
                self.problems.append(f'{name}="{a[name]}": nothing may load from the network')
        if tag in ("style", "script"):
            self._capture = tag
            if tag == "script" and a.get("src") and not a["src"].startswith("assets/"):
                self.problems.append(f"script {a['src']}: only scripts under assets/ may be loaded")
        if tag in _SKIP:
            self.skip += 1
            return
        if tag in _VOID or self.skip:
            return
        marks = [m for m in _MARKS if m in a]
        if len(marks) > 1:
            self.problems.append(f"<{tag}> carries more than one of {', '.join(_MARKS)}")
        mark = marks[0] if marks else None
        if mark and any(m for _, m in self.stack):
            self.problems.append(f"<{tag} {mark}> is inside another marked element")
        self.stack.append((tag, mark))
        if mark:
            self.buffers.append([])

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
            self._capture = None
            return
        if tag in _VOID or self.skip or not self.stack:
            return
        while self.stack:
            open_tag, mark = self.stack.pop()
            if mark:
                text = " ".join("".join(self.buffers.pop()).split())
                if text:
                    self.marks.append(Mark(mark.removeprefix("data-"), text))
            if open_tag == tag:
                break

    def handle_data(self, data):
        if self._capture == "style":
            self.styles.append(data)
            return
        if self._capture == "script":
            self.scripts.append(data)
            return
        if self.skip:
            return
        if not data.strip():
            if self.buffers:
                self.buffers[-1].append(" ")
            return
        if not self.buffers:
            self.problems.append(f'text "{data.strip()[:40]}" is not inside a marked element')
            return
        self.buffers[-1].append(data)


def _css_problems(css: str) -> list[str]:
    problems = []
    for hexcode in re.findall(r"#[0-9a-fA-F]{3,8}\b", css):
        full = hexcode.lower()
        if len(full) in (4, 5):
            full = "#" + "".join(c * 2 for c in full[1:4])
        if full[:7] not in KIT_PALETTE and full not in KIT_PALETTE:
            problems.append(f"colour {hexcode} is not in the palette")
    for faces in re.findall(r"font-family\s*:\s*([^;}]+)", css):
        for face in faces.split(","):
            if face.strip().strip("\"'").lower() not in FACES | {"geist mono", "monospace"}:
                problems.append(f"face {face.strip()} is not the brand's (Fraunces, Geist, Geist Mono)")
    if re.search(r"@import|url\(\s*['\"]?(https?:)?//", css):
        problems.append("styles may not load anything from the network")
    return problems


_FILTER_VALUE = re.compile(r"filter\s*:\s*([^,}\n]+)")


def filter_problems(script: str) -> list[str]:
    """A page that dims with brightness() must name it in every filter it tweens: GSAP starts a function missing from
    the start value at 0, so brightness(0) flashes the card black (round 2, 17 Dec 2026)."""
    if "brightness(" not in script:
        return []
    bad = [value.strip() for value in _FILTER_VALUE.findall(script) if "blur(" in value and "brightness(" not in value]
    return [f"script: filter {v} has no brightness(): name blur() and brightness() in every filter" for v in dict.fromkeys(bad)]


def check_page(page: Path) -> tuple[list[str], list[Mark]]:
    """Code's locks on the agent's page: every text marked and checked, the palette, the faces, nothing loaded, no clock."""
    reader = _PageReader()
    reader.feed(page.read_text(encoding="utf-8"))
    reader.close()
    problems = list(dict.fromkeys(reader.problems))
    problems += _css_problems("\n".join(reader.styles))
    script = "\n".join(reader.scripts)
    for pattern, why in _FORBIDDEN_JS:
        if "template literal" in why:
            continue
        if pattern.search(script):
            problems.append(f"script: {why}")
    problems += filter_problems(script)
    for m in reader.marks:
        checker = {"said": said_problem, "label": label_problem, "detail": detail_problem}.get(m.kind)
        if checker and (problem := checker(m.text)):
            problems.append(problem)
        if m.kind == "ui" and len(m.text) > 40:
            problems.append(f'data-ui "{m.text}" is longer than 40 characters')
        if m.kind in ("text", "ui", "detail"):
            problems += [f'"{m.text}": {v.message}' for v in compliance.check_text(m.text)]
    return problems, reader.marks


def caption_texts(marks: list[Mark]) -> list[str]:
    return list(dict.fromkeys(m.text for m in marks if m.kind in ("text", "said")))


def caption_problems(written: dict[str, str], links: dict[str, str], marks: list[Mark],
                     still: bool = False) -> tuple[list[str], dict[str, str]]:
    final = cap.fill_links(written, links)
    # A reel's captions tell the story in their own words (Kenneth, 17 Dec 2026): quotes must still be real, but the
    # screen is not repeated. An image's must repeat its words: images never carry text that is not also in copy.
    problems = cap.draft_problems(written) or cap.final_problems(final, caption_texts(marks), list(SENTENCES),
                                                                 require_shown=still)
    return problems, final


def template_for(reel: Path, piece_id: str, still: bool = False) -> Template:
    if still:  # one picture at 0.5 s; reading time is a video's measure, so line_unread does not apply
        return Template(id=piece_id, format="image", folder=reel, scenes=0, height=1350, still_at=0.5,
                        description="A feed image the brag agent designed.",
                        accepted_warnings=ACCEPTED_WARNINGS | frozenset({("line_unread", "*")}))
    return Template(id=piece_id, format="reel", folder=reel, scenes=0, description="A reel the brag agent designed.",
                    accepted_warnings=ACCEPTED_WARNINGS)


def read_captions(reel: Path) -> dict[str, str]:
    try:
        data = json.loads((reel / "captions.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {p: str(data.get(p, "")).strip() for p in cap.PLATFORMS}


GLANCE_SYSTEM = """You are the owner of a small US med spa, scrolling Instagram between clients. An image from Brin
Front Desk (a virtual assistant that answers a med spa's phone) passes on screen for about two seconds. Say honestly
what you took away from it in that time, as one plain sentence in your own words. Then judge it: an image passes only
when that takeaway is clear without decoding anything (no legend, chart or riddle to work out) and says what the post
meant to say. If it does not pass, name what got in the way and what one change would make the point land, in a
sentence each. Judge only the message, not the brand rules or the wording: other checks cover those."""

GLANCE_SCHEMA = {
    "type": "object",
    "properties": {
        "takeaway": {"type": "string"},  # what an owner got from two seconds, in one sentence
        "clear": {"type": "boolean"},  # got without decoding anything
        "on_message": {"type": "boolean"},  # the takeaway is the post's message
        "problems": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["takeaway", "clear", "on_message", "problems"],
    "additionalProperties": False,
}


def glance_prompt(idea: Idea | None, message: str) -> str:
    meant = message or "(the agent wrote no Message line in NOTES.md)"
    about = f"\n\nThe idea it was made for:\n{_idea_block(idea)}" if idea is not None else ""
    return f"The image is above. What it meant to say, in one sentence: {meant}{about}"


def written_message(reel: Path) -> str:
    """The agent's `Message: ...` line in NOTES.md (SKILL.md, "Stills"), or an empty string."""
    try:
        notes = (reel / "NOTES.md").read_text(encoding="utf-8")
    except OSError:
        return ""
    found = re.search(r"^\W*Message\W*:\s*(.+)$", notes, re.M | re.I)
    return found.group(1).strip(" *_`")[:300] if found else ""


def glance(claude, studio, reel: Path, idea: Idea | None) -> list[str]:
    """The glance test on a still: a picture of it, two seconds of an owner's attention, one sentence. Problems when
    the point is unclear or is not the post's message (Kenneth, 17 Dec 2026: "what the hell does it mean?")."""
    shots = reel.parent / "glance"  # outside reel/, so nothing of it is posted
    try:
        pictures = studio.frames(template_for(reel, "glance", still=True), [0.5], shots)
    finally:
        shutil.rmtree(shots, ignore_errors=True)
    if not pictures:
        return ["glance: no picture of the still could be taken to judge it"]
    verdict = claude.structured(step="content.brag-glance", model=OPUS, system=GLANCE_SYSTEM,
                                prompt=glance_prompt(idea, written_message(reel)), schema=GLANCE_SCHEMA,
                                effort="medium", max_tokens=2000, images=[pictures[0][1]])
    if verdict.get("clear") is True and verdict.get("on_message") is True:
        return []
    took = str(verdict.get("takeaway") or "").strip()
    listed = [str(x).strip() for x in verdict.get("problems") or [] if str(x).strip()]
    lead = f'an owner glancing at it takes away "{took}"' if took else "an owner glancing at it takes nothing away"
    return [f"glance: {lead}; " + (" ".join(listed) or "the point is not clear at a glance")]


def make_gate(claude, kb: KnowledgeBase, links: dict[str, str], cli: str = CLI, studio=None,
              still: bool = False, idea: Idea | None = None) -> Callable[[Path], list[str]]:
    """The gate every post goes through, for a reel the agent made: code's locks on the page, the captions' rules, the
    HyperFrames check, then the Opus review; for a still, last, the glance test. Returns the problems (empty: it
    passes)."""
    from .editor import Studio
    from .script import REVIEW_EFFORT, REVIEW_SCHEMA, REVIEW_SYSTEM, review_prompt

    studio = studio or Studio(cli)

    def gate(reel: Path) -> list[str]:
        problems, marks = check_page(reel / "index.html")
        written = read_captions(reel)
        final: dict[str, str] = {}
        if not any(written.values()):
            problems.append("reel/captions.json is missing, empty or not valid JSON.")
        else:
            found, final = caption_problems(written, links, marks, still)
            problems += [f"captions: {p}" for p in found]
        if not problems:
            check, _ = studio.check(template_for(reel, "gate", still))
            problems += [f"check: {p}" for p in check]
        if not problems:
            verdict = claude.structured(step="content.review", model=OPUS, system=REVIEW_SYSTEM,
                                        prompt=review_prompt(kb, [m.text for m in marks], final),
                                        schema=REVIEW_SCHEMA, effort=REVIEW_EFFORT)
            listed = [str(x) for x in verdict.get("problems") or [] if str(x).strip()]
            if verdict.get("passes") is not True or listed:
                problems += [f"review: {x}" for x in listed] or ["review: failed without a reason"]
        if not problems and still:
            problems += glance(claude, studio, reel, idea)
        return problems

    return gate


# ---------------------------------------------------------------- one reel, for the daily flow



@dataclass
class ReelOutcome:
    status: str  # passed, failed
    folder: Path | None = None  # the finished reel/ (page, assets, captions.json, NOTES.md)
    captions: dict[str, str] = field(default_factory=dict)  # finished, links in
    cost_usd: float = 0.0  # the agent session's own cost (the gate's review is recorded by the Claude wrapper)
    reason: str = ""
    notes: list[str] = field(default_factory=list)


def make_reel(claude, kb: KnowledgeBase, idea: Idea, workspace: Path, today: date, links: dict[str, str],
              ceiling: float, env: dict[str, str], feedback: str | None = None,
              on_log: Callable[[str], None] = lambda line: None, runner=None, cli: str = CLI,
              still: bool = False, gate: Callable[[Path], list[str]] | None = None) -> ReelOutcome:
    """One reel: prepare the workspace, run the session with the gate every post goes through, then keep only reel/.
    Never raises for a reel that did not pass: the outcome says why, and what it cost (the flow records it)."""
    runner = runner or run_session
    prepare(workspace, kb, idea, today, feedback, still)
    # The session builds only: fixing inside it re-reads its whole conversation every turn ($2.76 for 5 turns).
    session = runner(workspace, AgentLimits(budget_usd=build_budget(ceiling), fix_rounds=0), env=env, model=OPUS,
                     on_log=on_log, gate=None, prompt=STILL_PROMPT if still else PROMPT)
    notes = [line for line in session.log if line.startswith(("[cost]", "[stop]", "[ceiling]"))]
    for extra in (".claude", "kit", "patterns", "reference", "still"):  # the copies it worked from: megabytes a reel
        shutil.rmtree(workspace / extra, ignore_errors=True)
    reel = workspace / "reel"
    if session.hit_ceiling or session.is_error:
        why = "it reached its spending limit" if session.hit_ceiling else (session.subtype or "the agent stopped")
        return ReelOutcome("failed", cost_usd=session.cost_usd, notes=notes,
                           reason=f"The video agent did not finish the {'image' if still else 'reel'}: {why}.")
    gate = gate or make_gate(claude, kb, links, cli, still=still, idea=idea)
    problems = gate(reel)
    notes.append("[gate after the build] " + ("passed" if not problems else "; ".join(problems)))
    for round_no in range(1, FIX_ROUNDS + 1):
        if not problems or session.cost_usd > ceiling - 0.3:  # nothing to fix, or no room left to fix it
            break
        unapplied = fix_page(claude, reel, problems, still)
        problems = gate(reel)
        notes.append(f"[fix {round_no}] " + ("; ".join(f"not applied: {u}" for u in unapplied) + "; " if unapplied else "")
                     + ("passed" if not problems else "; ".join(problems)))
    if problems:
        return ReelOutcome("failed", cost_usd=session.cost_usd, notes=notes,
                           reason="It did not pass the checks every post goes through: " + "; ".join(problems)[:1900])
    problems, marks = check_page(reel / "index.html")
    found, final = caption_problems(read_captions(reel), links, marks, still)
    if problems or found:  # the gate passed it, but check once more what will actually be posted
        return ReelOutcome("failed", cost_usd=session.cost_usd, notes=notes,
                           reason="The finished reel failed its last check: " + "; ".join(problems + found)[:1800])
    return ReelOutcome("passed", folder=reel, captions=final, cost_usd=session.cost_usd, notes=notes)


FIX_SYSTEM = """You fix a finished Brin Front Desk post (a HyperFrames page, reel or 4:5 image, and its captions) so it
passes the checks code ran on it. Change as little as possible: only what each problem names, keeping the design, the
story and every other text as they are. Return exact find-and-replace edits: each "old" must be copied from the file
character for character and must occur in it exactly once; "new" replaces it.

The page's rules (code checks them again after your edits):
- Every text sits in exactly one marked element: data-text (the post's own words; captions repeat them for an image),
  data-said (only the product's exact sentences listed below, word for word), data-label (only the screen labels listed
  below), data-ui (made-up text on a product mock-up, at most 40 characters), data-detail (a small detail, at most 3
  words: a time, an hour). Text too long for its mark moves to another element with the right mark.
- Never "AI", no em dashes, never "booked" or "confirmed", no names for callers or clients, no claims beyond the
  product's facts. Only the brand palette; filters name blur() and brightness() together.
- On clinical questions, captions say only that the line does not answer them and passes them to the team: never
  that it answers them, never "the same words every time", no emergencies.
- A "glance:" problem means an owner scrolling past did not get the image's point in two seconds. Make the headline
  (the two data-text lines) state the message plainly, remove or shrink whatever distracts from it, and repeat any new
  words in every caption.
- Captions: Facebook and LinkedIn carry {link} exactly once; Instagram has no {link} and writes brinfrontdesk.com/demo;
  no line starts with one word and a colon; quote only texts shown on the page, word for word."""

FIX_SCHEMA = {
    "type": "object",
    "properties": {
        "edits": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"file": {"type": "string", "enum": ["index.html", "captions.json"]},
                               "old": {"type": "string"}, "new": {"type": "string"}},
                "required": ["file", "old", "new"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["edits"],
    "additionalProperties": False,
}


def fix_page(claude, reel: Path, problems: list[str], still: bool = False) -> list[str]:
    """One cheap Claude call (the page and captions only, not the agent's whole conversation) that returns exact edits
    for what the gate found. Applies each edit whose text occurs exactly once; returns the ones it could not apply."""
    page, captions = (reel / "index.html").read_text(encoding="utf-8"), (reel / "captions.json")
    sentences = "\n".join(f"- {s}" for s in SENTENCES)
    prompt = ("What code found:\n" + "\n".join(f"- {p}" for p in problems)
              + f"\n\nThe product's exact sentences (data-said):\n{sentences}\n\nThe screen labels (data-label): "
              + ", ".join(sorted(UI_LABELS)) + f"\n\nThis is a {'4:5 image' if still else 'reel'}.\n\n"
              + f"captions.json:\n{captions.read_text(encoding='utf-8') if captions.is_file() else '{}'}\n\n"
              + f"index.html:\n{page}")
    answer = claude.structured(step="content.brag-fix", model=OPUS, system=FIX_SYSTEM, prompt=prompt,
                               schema=FIX_SCHEMA, effort="medium")
    unapplied = []
    for edit in answer.get("edits") or []:
        target = reel / str(edit.get("file"))
        old, new = str(edit.get("old", "")), str(edit.get("new", ""))
        text = target.read_text(encoding="utf-8") if target.is_file() else ""
        if not old or text.count(old) != 1:
            unapplied.append(old[:60] or "(empty)")
            continue
        target.write_text(text.replace(old, new), encoding="utf-8")
    return unapplied


# What the agent's shell may see of the server's environment. The SDK adds options.env on top of the server's whole
# environment, so everything else (the database URL, the Resend key, the Google key, the internal token) is blanked.
_SAFE_ENV = {"PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "TERM", "TZ", "TMPDIR", "TEMP", "TMP",
             "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "APPDATA", "LOCALAPPDATA", "USERPROFILE", "PROGRAMDATA",
             "PROGRAMFILES", "NODE_ENV", "NODE_PATH", "PUPPETEER_CACHE_DIR"}


def agent_env(api_key: str, inherited: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for the agent session: its API key, quiet tools, the engine importable (for the lock check),
    and every other inherited variable blanked, so no secret on the server is readable from the agent's shell."""
    import os
    import sys

    inherited = dict(os.environ if inherited is None else inherited)
    env = {k: "" for k in inherited if k.upper() not in _SAFE_ENV and not k.upper().startswith(("HYPERFRAMES_", "LC_"))}
    repo = str(Path(__file__).resolve().parents[2])
    env.update({
        "ANTHROPIC_API_KEY": api_key, "DISABLE_TELEMETRY": "1", "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1",
        "HYPERFRAMES_NO_UPDATE_CHECK": "1", "PYTHONPATH": repo,
        # this Python first, so `python -m engine.content.brag_agent locks reel` runs with the engine's packages
        "PATH": str(Path(sys.executable).parent) + os.pathsep + inherited.get("PATH", inherited.get("Path", "")),
    })
    return env


def locks_report(reel: Path, still: bool = False) -> list[str]:
    """Code's own page and caption checks, as the agent runs them on itself before handing back (links stand in)."""
    problems, marks = check_page(reel / "index.html")
    written = read_captions(reel)
    if not any(written.values()):
        return problems + ["reel/captions.json is missing, empty or not valid JSON."]
    found, _ = caption_problems(written, {p: "https://brinfrontdesk.com/demo" for p in cap.LINKED_PLATFORMS}, marks, still)
    return problems + [f"captions: {p}" for p in found]


def missing_pieces() -> list[str]:
    """What the server lacks to run the agent (checked at start when BRAG_ENABLED=1): the SDK and every skill."""
    missing = []
    try:
        import claude_agent_sdk  # noqa: F401
    except ImportError:
        missing.append("the claude-agent-sdk package")
    sources = skill_sources()
    missing += [f"the {name} skill" for name in SKILLS if name not in sources]
    return missing


def shown_texts(folder: Path) -> list[str]:
    """What the viewer reads, in order (for emails and the dashboard): the reel's own words and the product's."""
    try:
        return caption_texts(check_page(folder / "index.html")[1])
    except OSError:
        return []


if __name__ == "__main__":  # python -m engine.content.brag_agent locks reel [--still]: the agent's own check
    import sys

    args = sys.argv[1:]
    if len(args) < 2 or args[0] != "locks":
        sys.exit("usage: python -m engine.content.brag_agent locks <reel folder> [--still]")
    found = locks_report(Path(args[1]), "--still" in args)
    print("clean" if not found else "\n".join(found))
    sys.exit(1 if found else 0)
