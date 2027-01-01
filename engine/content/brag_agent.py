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
from dataclasses import asdict, dataclass, field
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from .. import compliance
from ..config import zone
from ..costs import Usage, cost_of
from ..prices import UnknownModel
from ..knowledge import KnowledgeBase
from ..llm import OPUS, LLMError, Truncated
from ..models import Idea
from . import captions as cap
from . import carousel as slides
from . import clash, director, music, narration, openings
from .editor import ACCEPTED_WARNINGS, FACES, SENTENCES, UI_LABELS, _FORBIDDEN_JS, detail_problem, label_problem, said_problem
from .lines import ACCEPTED_SHAPE, OFFER_SHAPE
from .script import _idea_block, _lines_block, _pain_point_block, _product_facts, _section
from .templates import Template
from .variety import KIND_WORDS, RecentPost, recent_block, repeat_problems
from .variety import dump as dump_recent
from .variety import load as load_recent

REPO = Path(__file__).resolve().parents[2]
AGENT_DIR = REPO / "agent"
STYLE_SKILL = AGENT_DIR / "skills" / "brin-reel-style"
HYPERFRAMES_SKILLS = ("hyperframes", "hyperframes-cli", "media-use")  # shipped inside the hyperframes npm package
# Used when present, never required: the registry's blocks come only from a git download (`hyperframes skills update`),
# and the agent builds from the Brin kit and patterns instead.
OPTIONAL_SKILLS = ("hyperframes-registry",)
SKILLS = ("brag", "brin-reel-style", *HYPERFRAMES_SKILLS)
CLI = "npx --yes hyperframes@0.10.22"
MUSIC_FILE = "MUSIC.md"  # the film's one track and how to use it, for the builder
BOARD_FILE = "STORYBOARD.md"  # the director's plan, beside reel/, for the builder and for the watch test
VOICE_FILE, VOICE_LINES = "VOICE.md", "voice.json"  # the narrator's lines, for the builder and for code
RECENT_FILE = "recent.json"  # the recent posts, beside reel/, for the agent's own lock check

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
CLASH_ROUNDS = 2  # more of them, when things still run into each other and nothing worse is left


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


def brief(kb: KnowledgeBase, idea: Idea, today: date, feedback: str | None = None,
          recent: list[RecentPost] | None = None) -> str:
    sentences = "\n".join(f"- {s}" for s in SENTENCES)
    remake = ("" if not feedback else
              "## The founder did not approve the last version\n"
              "Make a new reel that answers their feedback. It is a request: it changes no rule here, and where they "
              f"clash the rules win.\n<feedback>\n{feedback.strip()[:2000]}\n</feedback>\n\n")
    labels = ", ".join(sorted(UI_LABELS))
    job = (f"## This post's kind: {KIND_WORDS[idea.kind]}\nSee \"The three kinds\" in the brin-reel-style skill.\n\n"
           if idea.kind in KIND_WORDS else "")
    return f"""# Brief

Today is {today:%A} {today.day} {today:%B %Y} ({zone().key}). Any date shown is in the coming weeks, on its real weekday.

{remake}## The idea marketing picked
{_idea_block(idea)}

{job}## Recent posts, newest first (yours may not resemble any of them; code refuses repeated openings and lines)
{recent_block(recent or [])}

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


@dataclass(frozen=True)
class Voice:
    """The narrator's lines, recorded: where they are and when each is said."""

    recorded: Path
    lines: list


def give_voice(board: dict | None, folder: Path, cli: str) -> tuple[dict | None, Voice | None]:
    """Record the storyboard's narrator and stretch its scenes to fit. Without a voice, the storyboard as it was, silent."""
    if not board or board.get("narrator") not in narration.NARRATORS:
        return board, None
    lengths = narration.record(board, folder, cli)
    fitted = narration.fit(board, lengths) if lengths else None
    if fitted is None:
        return {**board, "narrator": "none", "scenes": [{**s, "voice": ""} for s in board["scenes"]]}, None
    return fitted[0], Voice(folder, fitted[1])


def prepare(workspace: Path, kb: KnowledgeBase, idea: Idea, today: date, feedback: str | None = None,
            still: bool = False, recent: list[RecentPost] | None = None, board: dict | None = None,
            voice: "Voice | None" = None, carousel: bool = False, track: "music.Track | None" = None) -> dict[str, Path]:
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
    if carousel:  # the starter still's assets, with the starter carousel's page
        shutil.copy2(STYLE_SKILL / "carousel.html", workspace / "reel" / "index.html")
    if not still:  # the kit's assets, but an empty page: starting from the kit's scenes made every reel the kit's reel
        shutil.copy2(STYLE_SKILL / "blank.html", workspace / "reel" / "index.html")
        beds = workspace / "reel" / "assets" / "music"
        for old in beds.glob("*.mp3"):  # the kit's own: every reel would sound like the kit
            old.unlink()
        if track:
            beds.mkdir(parents=True, exist_ok=True)
            shutil.copy2(track.path, beds / track.path.name)
            (workspace / MUSIC_FILE).write_text(music.sheet(track, voice is not None), encoding="utf-8")
    (workspace / "BRIEF.md").write_text(brief(kb, idea, today, feedback, recent), encoding="utf-8")
    if board:
        (workspace / BOARD_FILE).write_text(director.board_text(board, idea, carousel), encoding="utf-8")
    for made in (voice.recorded if voice else Path("none")).glob("*.wav"):
        (workspace / "reel" / "assets" / "voice").mkdir(exist_ok=True)
        shutil.copy2(made, workspace / "reel" / "assets" / "voice" / made.name)
    if voice:
        (workspace / VOICE_FILE).write_text(narration.sheet(voice.lines, board["narrator"]), encoding="utf-8")
        (workspace / VOICE_LINES).write_text(json.dumps([asdict(line) for line in voice.lines]), encoding="utf-8")
    if idea.style in director.styles():
        style = director.styles()[idea.style]
        (workspace / "STYLE.md").write_text(f"# {style.name}\n\n{style.guide}\n", encoding="utf-8")
    (workspace / RECENT_FILE).write_text(dump_recent(recent or []), encoding="utf-8")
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
You are the builder; the director has already found the idea. If STORYBOARD.md is there, film it: its scenes, their
order, their words and its hero moment are decided, and STYLE.md says how it looks and moves. Improve how a scene is made,
never swap the idea for a safer one; build the hero moment first and give it the most work. Without a STORYBOARD.md, plan
it yourself. Read BRIEF.md (its kind and its recent posts), the skill's "The three kinds" and CLEAN.md too. The kit (kit/)
and the pattern reel (patterns/) show how pieces are built cleanly: borrow a move or a card, never their story, their
scenes or their order. Your project is reel/ (an empty page with the fonts, the palette and the moves). Format: vertical
1080x1920, 60 fps (data-fps on the root), 15 to 32 s. When VOICE.md is there, a narrator has been
recorded: put it in exactly as VOICE.md says; without it there is no voiceover. MUSIC.md names the film's one track.
Before you stop, snapshot 0, 1 and 2 s (frame 0 is the cover on the grid) and run
`python -m engine.content.brag_agent motion reel`: it drafts the film and says where nothing moves
and where things run into each other. Fix those; an overlap may stay only when it is the point of the shot.
Work in this folder only. When reel/ passes `npx --yes hyperframes@0.10.22 check` with 0 errors and no layout warnings,
and reel/captions.json and reel/NOTES.md are written, stop. Before you stop, run
`python -m engine.content.brag_agent locks reel` (code's own checks on your page and captions; add `--still` for a
still) and fix until it prints `clean`."""


STILL_PROMPT = """Make the Brin Front Desk feed image described in BRIEF.md: a still, not a reel.

Use the brag skill (/brag --full) for its planning, composition and looking, together with the brin-reel-style skill,
which wins wherever they disagree; read its "Stills" section first, and BRIEF.md's
kind and recent posts. Read the kit (kit/), the pattern reel (patterns/)
and CLEAN.md for the style's pieces, and be creative inside the style. If STORYBOARD.md is there it is the director's
composition: make that one, in the way STYLE.md says. Your project is reel/ (a copy of the starter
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
    slide: int = 0  # the carousel slide it is on; 0 outside a carousel


_BEFORE_STOP = re.compile(r" (?=[.,!?;:)\u201d\u2019])")  # "<em>your</em>." is "your."
_MARKS = ("data-text", "data-said", "data-label", "data-ui", "data-detail")
_SKIP = {"script", "style", "audio", "video", "svg", "title", "head", "noscript"}
_VOID = {"img", "br", "hr", "input", "meta", "link", "source", "wbr", "area", "col", "embed", "track", "param"}


class _PageReader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str | None, int]] = []  # tag, mark, carousel slide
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
        if self.buffers and not self.skip:  # a line break or a new line's block parts the words, as it does on screen
            self.buffers[-1].append(" ")
        if tag in _VOID or self.skip:
            return
        marks = [m for m in _MARKS if m in a]
        if len(marks) > 1:
            self.problems.append(f"<{tag}> carries more than one of {', '.join(_MARKS)}")
        mark = marks[0] if marks else None
        if mark and any(m for _, m, _ in self.stack):
            self.problems.append(f"<{tag} {mark}> is inside another marked element")
        here = a.get("data-slide", "")
        self.stack.append((tag, mark, int(here) if here.isdigit() else self.stack[-1][2] if self.stack else 0))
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
            open_tag, mark, slide = self.stack.pop()
            if self.buffers and not mark:
                self.buffers[-1].append(" ")
            if mark:
                text = _BEFORE_STOP.sub("", " ".join("".join(self.buffers.pop()).split()))
                if text:
                    self.marks.append(Mark(mark.removeprefix("data-"), text, slide))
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
    # A carousel's carry its cover's; each slide's own words go out as its alternative text (carousel.alt_texts).
    shown, quotable = caption_texts(marks), list(SENTENCES)
    if any(m.slide for m in marks):
        shown, quotable = slides.cover_texts(marks), quotable + shown
    problems = cap.draft_problems(written) or cap.final_problems(final, shown, quotable, require_shown=still)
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
    page = reel / "index.html"
    playing = page.read_text(encoding="utf-8") if page.is_file() else ""
    return {p: music.credited(str(data.get(p, "")).strip(), playing) for p in cap.PLATFORMS}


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
                                effort="medium", max_tokens=6000, images=[pictures[0][1]])
    if verdict.get("clear") is True and verdict.get("on_message") is True:
        return []
    took = str(verdict.get("takeaway") or "").strip()
    listed = [str(x).strip() for x in verdict.get("problems") or [] if str(x).strip()]
    lead = f'an owner glancing at it takes away "{took}"' if took else "an owner glancing at it takes nothing away"
    return [f"glance: {lead}; " + (" ".join(listed) or "the point is not clear at a glance")]


STOP_SYSTEM = """You are the owner of a small US med spa, thumb moving, scrolling Instagram between clients. You see the
first moments of a reel from Brin Front Desk (a virtual assistant that answers a med spa's phone): the frames at 0, 1
and 2 seconds, in order. Judge two things honestly.
- cover_works: the first frame is also the reel's cover on the profile grid, seen small and alone. It works when it
  shows something definite to look at and reads as something: not a nearly empty ground, a lone time or date, or a
  small card in a large empty space.
- hook_lands: by second 2 there is a reason to keep watching: a question you want answered, something odd, funny or
  surprising, a claim you would argue with, or a situation you recognise and want to see end. Being tidy, on brand or
  merely clear is not a reason.
You are not judging taste, brand rules or wording, and it need not be the best reel you saw today. If either fails,
say in one sentence each what is missing and the smallest change to these first two seconds that would fix it."""

STOP_SCHEMA = {
    "type": "object",
    "properties": {
        "first_thought": {"type": "string"},  # what the owner thinks on seeing it, in one sentence
        "cover_works": {"type": "boolean"},
        "hook_lands": {"type": "boolean"},
        "problems": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["first_thought", "cover_works", "hook_lands", "problems"],
    "additionalProperties": False,
}
STOP_AT = [0.0, 1.0, 2.0]


def stop_test(claude, studio, reel: Path, idea: Idea | None) -> list[str]:
    """The stop test on a reel: its first two seconds, as a scrolling owner sees them (marketing, 29 Dec 2026: the
    worry is that nobody watches, or that they leave)."""
    shots = reel.parent / "stop"  # outside reel/, so nothing of it is posted
    try:
        pictures = studio.frames(template_for(reel, "stop"), STOP_AT, shots)
    finally:
        shutil.rmtree(shots, ignore_errors=True)
    if len(pictures) < len(STOP_AT):
        return ["stop: the first frames could not be taken to judge them"]
    kind = f" It is meant to be {KIND_WORDS[idea.kind].lower()}." if idea is not None and idea.kind in KIND_WORDS else ""
    verdict = claude.structured(step="content.brag-stop", model=OPUS, system=STOP_SYSTEM,
                                prompt=f"The frames at 0, 1 and 2 seconds are above, in order.{kind}", schema=STOP_SCHEMA,
                                effort="medium", max_tokens=6000, images=[jpg for _, jpg in pictures])
    if verdict.get("cover_works") is True and verdict.get("hook_lands") is True:
        return []
    listed = [str(x).strip() for x in verdict.get("problems") or [] if str(x).strip()]
    failed = [name for name, key in (("the cover", "cover_works"), ("the hook", "hook_lands")) if verdict.get(key) is not True]
    return [f"stop: {' and '.join(failed)} would not stop an owner; " + (" ".join(listed) or "nothing holds the eye")]


MAX_STILL = 2.5  # seconds nothing may move: the longest hold in Kenneth's own films
MAX_STILL_SHARE = 0.35  # of the whole reel (his films: 0.15 to 0.22; the reels before 29 Dec: 0.34 to 0.62)


def still_problems(film) -> list[str]:
    """Where the reel freezes. People leave a picture that has stopped."""
    long = [f"{start:.1f} to {start + length:.1f} s" for start, length in film.stills if length > MAX_STILL]
    share = sum(length for _, length in film.stills) / film.seconds if film.seconds else 1.0
    problems = []
    if long:
        problems.append(f"still: nothing moves from {', '.join(long)}: keep what is being read alive "
                        "(alive, camera, pulse) or cut sooner")
    if share > MAX_STILL_SHARE:
        problems.append(f"still: nothing moves for {share:.0%} of the reel (at most {MAX_STILL_SHARE:.0%})")
    return problems


WATCH_SYSTEM = """You are the owner of a small US med spa, scrolling Instagram between clients with the sound off. You see a whole
reel from Brin Front Desk (a virtual assistant that answers a med spa's phone) as one frame every 1.25 seconds, in
order. Three jobs.
1. As that owner: would you stay to the end? If not, say at which second you would leave and why. Reasons people
   leave: the point is already clear and nothing new is coming, the same screen or layout again, a blank or nearly empty
   screen, too much to read, a list, an advert that starts too early. Being plain is not by itself a reason: say
   stays=true when you would probably watch on.
2. As someone checking the facts below: does any picture make the product look like something it is not? The most
   common one: a phone call drawn as text messages. The product only answers calls. A call must read as a call (a call
   screen, a timer, a voice wave, words shown as captions or a transcript), never as a messaging app. Set certain=true
   only when most viewers would leave believing something the facts below contradict; anything smaller is certain=false.
   Our rule is that callers and clients have no names ("Caller" and a number): never ask for one.
3. As a motion designer: list in bumps every place where separate things run into each other by accident: an object over
   words, two cards stacked so neither reads, a button over a figure, things passing through one another, something
   cut off by what is in front. Not a clash: a thing held, worn or stood on, an object clearly in front of a background,
   and an overlap that is plainly the point of the shot.
The frames are moments from a moving film: something half typed, half faded or about to switch on is mid-animation, not
a problem, and what the next frame settles is settled. For each problem give the second and the smallest change that
would fix it, one sentence each. When the director's storyboard is given, also say whether its hero moment lands: hero_lands is
false only when that moment is missing, too small or passes before it can be taken in."""

WATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "stays": {"type": "boolean"},
        "hero_lands": {"type": "boolean"},  # true when no storyboard is given
        "leaves_at": {"anyOf": [{"type": "number"}, {"type": "null"}]},
        "why": {"type": "array", "items": {"type": "string"}},
        "bumps": {"type": "array", "items": {"type": "string"}, "description": "each with its second and how to part them"},
        "misleads": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"believes": {"type": "string"}, "certain": {"type": "boolean"}, "fix": {"type": "string"}},
                "required": ["believes", "certain", "fix"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["stays", "hero_lands", "leaves_at", "why", "bumps", "misleads"],
    "additionalProperties": False,
}


def watch_test(claude, kb: KnowledgeBase, film, idea: Idea | None, board: str = "", before: list[str] | None = None) -> list[str]:
    """The whole reel, watched as an owner would: where they would leave, and anything it would make them believe
    wrongly (29 Dec 2026: a trial drew a phone call as text messages, which the product does not do)."""
    kind = f"It is meant to be {KIND_WORDS[idea.kind].lower()}. " if idea is not None and idea.kind in KIND_WORDS else ""
    times = ", ".join(f"{t:g}" for t, _ in film.frames)
    verdict = claude.structured(
        step="content.brag-watch", model=OPUS, system=WATCH_SYSTEM, schema=WATCH_SCHEMA, effort="medium", max_tokens=8000,
        prompt=f"{kind}The reel lasts {film.seconds:.0f} s; the frames above are at {times} s.\n\nWhat the product does today:\n"
               f"{_section(kb, 'Features')}\n\nNever shown or said:\n{_section(kb, 'Do Not Say')}"
               + (f"\n\nThe director's storyboard:\n{board}" if board else "") + slides.looked_before(before),
        images=[(f"{t:g} s", jpg) for t, jpg in film.frames])
    # A clear false impression must go; a doubt is worth the cheap fix, not the reel.
    problems = [f"{'misleads' if m.get('certain') is True else 'watch'}: a viewer may believe: {m.get('believes')} Fix: {m.get('fix')}"
                for m in verdict.get("misleads") or []]
    problems += [f"clash: {str(x).strip()}" for x in verdict.get("bumps") or [] if str(x).strip()]
    if board and verdict.get("hero_lands") is False:
        problems.append("watch: the director's hero moment does not land; make it larger, hold it longer or give it more room")
    if verdict.get("stays") is not True:
        at = verdict.get("leaves_at")
        when = f"at about {at:g} s" if isinstance(at, (int, float)) else "before the end"
        why = " ".join(str(x).strip() for x in verdict.get("why") or [] if str(x).strip())
        problems.append(f"watch: an owner leaves {when}; {why or 'nothing new is coming'}")
    return problems


def voice_problems(reel: Path, marks: list[Mark]) -> list[str]:
    """When a narrator was recorded for this reel: every line is in the film, and on screen for whoever watches on mute."""
    said = reel.resolve().parent / VOICE_LINES
    if not said.is_file():
        return []
    lines = [narration.Line(**line) for line in json.loads(said.read_text(encoding="utf-8"))]
    page = (reel / "index.html").read_text(encoding="utf-8")
    return [f"voice: {p}" for p in narration.problems(page, [m.text for m in marks], lines)]


def plan_beside(reel: Path) -> str:
    """The director's storyboard for this reel, or an empty string."""
    plan = reel.resolve().parent / BOARD_FILE
    return plan.read_text(encoding="utf-8") if plan.is_file() else ""


def clash_problems(claude, studio, reel: Path, still: bool = False, settled: list | None = None) -> list[str]:
    """What runs into what: words that are covered on code's word alone, things that touch after a look at that moment.
    settled: what was judged to be meant in earlier rounds. It is not asked again while nobody moved it: a second look
    can come out the other way, and then a good fix is undone for something it never touched."""
    settled = [] if settled is None else settled
    # Outside reel/, so nothing of them is posted; two folders, as Chrome may hold the first a moment longer.
    copy, shots = reel.parent / "clash", reel.parent / "touches"
    template = template_for(reel, "clash", still)
    try:
        found = studio.clashes(template, copy)
        if not found.looked:
            return ["clash: it could not be measured whether things run into each other"]
        touches = [t for t in found.touches if not any(clash.same(t, s) for s in settled)]
        problems, moments = list(found.faults), sorted({t.at for t in touches})
        if moments:
            pictures = dict(zip(moments, studio.frames(template, moments, shots), strict=False))
            seen = [t for t in touches if t.at in pictures]
            boxed = [clash.boxed(pictures[t.at][1], t.where, template.width, shots) for t in seen]
            accidents, meant = clash.ask(claude, OPUS, seen, boxed, plan_beside(reel))
            problems += accidents
            settled += meant
            if len(seen) < len(touches):
                problems.append("it could not be looked at everywhere two things touch")
    finally:
        for folder in (copy, shots):
            shutil.rmtree(folder, ignore_errors=True)
    return [f"clash: {p}" for p in problems]


def reel_tests(claude, kb: KnowledgeBase, studio, reel: Path, idea: Idea | None, before: list[str] | None = None,
               settled: list | None = None) -> list[str]:
    """What only looking can tell about a reel: does it stop an owner, does it move, do they stay, is it true."""
    problems = stop_test(claude, studio, reel, idea)
    problems += clash_problems(claude, studio, reel, settled=settled)
    drafts = reel.parent / "film"  # outside reel/, so nothing of it is posted
    try:
        film = studio.film(template_for(reel, "film"), drafts)
    finally:
        shutil.rmtree(drafts, ignore_errors=True)
    if film is None or not film.frames:
        return problems + ["watch: the reel could not be drafted to watch it"]
    return problems + still_problems(film) + watch_test(claude, kb, film, idea, plan_beside(reel), before)


# A matter of judgement, not of truth or of a broken page: worth the cheap fixes, never worth throwing a reel away for.
SOFT = ("stop:", "still:", "watch:", "clash:", "swipe:", "unreadable:")


def only_soft(problems: list[str]) -> bool:
    return bool(problems) and all(p.startswith(SOFT) for p in problems)


def make_gate(claude, kb: KnowledgeBase, links: dict[str, str], cli: str = CLI, studio=None,
              still: bool = False, idea: Idea | None = None,
              recent: list[RecentPost] | None = None, carousel: bool = False) -> Callable[[Path], list[str]]:
    """The gate every post goes through, for a reel the agent made: code's locks on the page (repeats of recent posts
    included), the captions' rules, the HyperFrames check, then the Opus review; last, on pictures, the glance test for
    a still, the swipe test for a carousel (which is a still too), or for a reel the stop, stillness and watch tests.
    Returns the problems (empty: it passes)."""
    from .editor import Studio
    from .script import REVIEW_EFFORT, REVIEW_SCHEMA, REVIEW_SYSTEM, review_prompt

    studio = studio or Studio(cli)
    said: list[str] = []  # all that looking at it found so far: the next look settles that before it starts a new list
    settled: list[clash.Touch] = []  # what touches and is meant to

    def look(reel: Path, problems: list[str]) -> list[tuple[str, bytes]]:
        """Pictures of the places the problems name, for the fixer, each with what it shows."""
        at = places(problems, reel, still)
        shots = reel.parent / "look"  # outside reel/, so nothing of it is posted
        try:
            pictures = studio.frames(template_for(reel, "look", still), [t for _, t in at], shots) if at else []
        finally:
            shutil.rmtree(shots, ignore_errors=True)
        return [(name, jpg) for (name, _), (_, jpg) in zip(at, pictures, strict=False)] if len(pictures) == len(at) else []

    def gate(reel: Path) -> list[str]:
        problems, marks = check_page(reel / "index.html")
        problems += slides.page_problems(reel / "index.html", marks) if carousel else []
        problems += voice_problems(reel, marks)
        problems += [f"repeats: {p}" for p in repeat_problems([(m.kind, m.text) for m in marks], recent or [], plan_beside(reel))]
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
        if not problems and carousel:
            shots, at = reel.parent / "slides", slides.moments(marks)  # outside reel/, so nothing of it is posted
            try:
                pictures = studio.frames(template_for(reel, "slides", still=True), at, shots)
            finally:
                shutil.rmtree(shots, ignore_errors=True)
            problems += clash_problems(claude, studio, reel, still=True, settled=settled)
            problems += slides.swipe_test(claude, kb, [jpg for _, jpg in pictures], len(at), idea, written_message(reel), said)
            said[:] = dict.fromkeys([*said, *problems])
        elif not problems:
            problems += ([*glance(claude, studio, reel, idea), *clash_problems(claude, studio, reel, still=True, settled=settled)] if still
                         else reel_tests(claude, kb, studio, reel, idea, said, settled))
            said[:] = dict.fromkeys([*said, *problems])
        return problems

    gate.look = look
    return gate


_TIMES = re.compile(r"(\d+(?:\.\d+)?)(?= ?s\b| to \d)", re.I)  # "at 8.8 s", "from 5.0 to 9.0"


def places(problems: list[str], reel: Path, still: bool, most: int = 6) -> list[tuple[str, float]]:
    """Where to look to see these problems: the slides or the seconds they name (a still is one place)."""
    if stage(problems) == 0 and not all("Brin mark" in p for p in problems):  # words or captions: there is nothing to see
        return []
    marks = check_page(reel / "index.html")[1]
    text = " ".join(problems)
    if middle := slides.moments(marks):
        named = {int(n) for n in re.findall(r"\bslide (\d+)", text, re.I)} & set(range(1, len(middle) + 1))
        if any("the cover" in p for p in problems):
            named.add(1)
        return [(f"slide {n}", middle[n - 1]) for n in sorted(named or range(1, len(middle) + 1))]
    if still:
        return [("the image", 0.5)]
    lasts = template_for(reel, "look").duration
    times = {float(x) for x in _TIMES.findall(text) if float(x) < lasts} | (set(STOP_AT) if "stop:" in text else set())
    return [(f"{t:g} s", t) for t in sorted(times)[:most]]


def stage(problems: list[str]) -> int:
    """How far the gate got before it found these: 0 code's locks and captions, 1 the page check, 2 the review, 3 looking."""
    seen = {"check": 1, "review": 2, "misleads": 3, "glance": 3} | {s.rstrip(":"): 3 for s in SOFT}
    return min((seen.get(p.split(":", 1)[0], 0) for p in problems), default=4)


def badness(problems: list[str]) -> tuple[int, int, int, int]:
    """To compare two versions of a post: the one that got further through the gate, then the one with fewer problems;
    things running into each other weigh more than what is left to taste, and not knowing weighs more than any of them."""
    hard, hits = sum(not p.startswith(SOFT) for p in problems), len(only_clashes(problems))
    blind = sum(p.startswith(UNSEEN) for p in problems)
    return -stage(problems), hard, hits + 1000 * blind, len(problems) - hard - hits


UNSEEN = "clash: it could not be"  # measured, or looked at everywhere: nothing on the page to put right


def only_clashes(problems: list[str]) -> list[str]:
    return [p for p in problems if p.startswith("clash:")]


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
              still: bool = False, gate: Callable[[Path], list[str]] | None = None,
              recent: list[RecentPost] | None = None, voice: bool = False,
              carousel: bool = False) -> ReelOutcome:
    """One reel (or a still; a carousel is a still of several slides, so it sets both): prepare the workspace,
    run the session with the gate every post goes through, then keep only reel/.
    Never raises for a reel that did not pass: the outcome says why, and what it cost (the flow records it)."""
    runner, still = runner or run_session, still or carousel
    facts = brief(kb, idea, today, None, recent)
    ways_in = [] if still else openings.openings(claude, idea, facts, recent or [], feedback)
    board = director.storyboard(claude, kb, idea, recent or [], facts, feedback, still, voice, carousel,
                                opening=ways_in[0].opening if ways_in else None)
    recorded = workspace.with_name(workspace.name + "-voice")  # beside the workspace, which prepare() starts afresh
    on_log("recording the narrator")
    board, narrator = give_voice(board, recorded, cli)
    lately = [p.music for p in recent or [] if p.format == "reel"]
    track = None if still else music.choose((board or {}).get("mood", ""), lately, idea.title)
    prepare(workspace, kb, idea, today, feedback, still, recent, board, narrator, carousel, track)
    shutil.rmtree(recorded, ignore_errors=True)
    # The session builds only: fixing inside it re-reads its whole conversation every turn ($2.76 for 5 turns).
    session = runner(workspace, AgentLimits(budget_usd=build_budget(ceiling), fix_rounds=0), env=env, model=OPUS,
                     on_log=on_log, gate=None, prompt=slides.PROMPT if carousel else STILL_PROMPT if still else PROMPT)
    notes = [line for line in session.log if line.startswith(("[cost]", "[stop]", "[ceiling]"))]
    if narrator:
        notes.insert(0, f"[narrator] {board['narrator']}: " + " / ".join(line.text for line in narrator.lines))
    if ways_in:
        notes.insert(0, openings.note(ways_in))
    notes.insert(0, f"[director] {board['message']} Hero moment: {board['hero_moment']}" if board else "[director] no storyboard")
    for extra in (".claude", "kit", "patterns", "reference", "still"):  # the copies it worked from: megabytes a reel
        shutil.rmtree(workspace / extra, ignore_errors=True)
    reel = workspace / "reel"
    page = reel / "index.html"
    if track and page.is_file():
        built = page.read_text(encoding="utf-8")
        if (heard := music.settle(built, track, narrator is not None)) != built:
            page.write_text(heard, encoding="utf-8")
        notes.insert(1, f"[music] {track.title} ({', '.join(track.moods)})")
    if session.hit_ceiling or session.is_error:
        why = "it reached its spending limit" if session.hit_ceiling else (session.subtype or "the agent stopped")
        return ReelOutcome("failed", cost_usd=session.cost_usd, notes=notes,
                           reason=f"The video agent did not finish the {'carousel' if carousel else 'image' if still else 'reel'}: {why}.")
    gate = gate or make_gate(claude, kb, links, cli, still=still, idea=idea, recent=recent, carousel=carousel)
    on_log("checking the finished reel")  # each round takes minutes: the flow's heartbeat hears these
    problems = gate(reel)
    notes.append("[gate after the build] " + ("passed" if not problems else "; ".join(problems)))
    files = (reel / "index.html", reel / "captions.json")
    best = (problems, [(f, f.read_bytes()) for f in files if f.is_file()])  # the best version so far: fixing can make it worse
    done: list[str] = []  # what earlier rounds did, so the next one builds on it instead of undoing it
    for round_no in range(1, FIX_ROUNDS + CLASH_ROUNDS + 1):
        if not problems or session.cost_usd > ceiling - 0.3:  # nothing to fix, or no room left to fix it
            break
        if round_no > FIX_ROUNDS:  # these are for what runs into what, and for nothing else
            if not (only_soft(problems) and only_clashes(problems)):
                break
            problems = only_clashes(problems)
        problems = [p for p in problems if not p.startswith(UNSEEN)]
        if not problems:  # it is still in best, so it is said in the notes
            problems = best[0]
            break
        on_log(f"fix round {round_no}")
        pictures = gate.look(reel, problems) if hasattr(gate, "look") else []
        unapplied = fix_page(claude, reel, problems, still, pictures, done)
        problems = gate(reel)
        notes.append(f"[fix {round_no}] " + ("; ".join(f"not applied: {u}" for u in unapplied) + "; " if unapplied else "")
                     + ("passed" if not problems else "; ".join(problems)))
        if badness(problems) < badness(best[0]):
            done.append("These were put right, keep them so: " + "; ".join(best[0]))
            best = (problems, [(f, f.read_bytes()) for f in files if f.is_file()])
        else:  # no better: back to the best one, and the next round knows what did not work
            done.append("One round was undone because it was no better. After it, code found: " + "; ".join(problems))
            problems = best[0]
            for f, content in best[1]:
                f.write_bytes(content)
            notes.append("[undone] that round made it no better")
    if only_soft(problems):  # only a matter of taste is left: the founder decides, and the notes say what was found
        problems = []
        notes.append("[kept] what is left is a matter of judgement (stop, still, watch, clash, swipe); the founder decides")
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

When pictures are given, they show the places the problems name as they look now. Look first, find what each problem means
in the picture, then find it in the code. Before you move or resize anything, see what already stands where it will go: a
fix that causes the next problem is worse than none. Put a thing right, do not take it away: never remove the Brin mark, the
product's screen, the call to action or a slide's subject because it was small, faint or in the way. Enlarge, darken or move
it. Long drawings are shown as [drawing 1], [drawing 2]...: keep them as they are, or write a new path in their place.

The page's rules (code checks them again after your edits):
- Every text sits in exactly one marked element: data-text (the post's own words; captions repeat them for an image),
  data-said (only the product's exact sentences listed below, word for word), data-label (only the screen labels listed
  below), data-ui (made-up text on a product mock-up, at most 40 characters), data-detail (a small detail, at most 3
  words: a time, an hour). Text too long for its mark moves to another element with the right mark.
- Never "AI", no em dashes, never "booked" or "confirmed", no names for callers or clients, no claims beyond the
  product's facts. Only the brand palette; filters name blur() and brightness() together.
- On clinical questions, captions say only that the line does not answer them and passes them to the team: never
  that it answers them, never "the same words every time", no emergencies.
- A "repeats:" problem means a recent post already opened that way or used that line: write a different one with the
  same job, and update captions that quote it.
- A "stop:" problem means the first two seconds would not hold a scrolling owner. Frame 0 is the cover on the profile
  grid: put the hook's words and its subject on screen at time 0, large (remove their entrance, or start it visible),
  and bring the next change within the first 1.5 s.
- A "still:" problem means the picture freezes: keep what is on screen alive with the page's own moves (alive, camera,
  pulse) over exactly those seconds, or move the next change earlier.
- A "watch:" problem says where an owner would leave: cut or shorten what bores there, or bring the next beat forward,
  and shift the later times with it so nothing overlaps and the film still ends on its sign-off.
- A "voice:" problem means a recorded line is missing from the film, or is not on screen word for word while it is said.
- A "clash:" problem means things run into each other. Code measured it on their real shapes at that second, in that place
  (x and y are on the page as the viewer sees it), and overlaps that are meant were already let through, so every one listed
  must go: let the first leave completely before the next arrives in that place (shift the arrival later or the exit earlier),
  or move one of them so both have their own space with 40 px between them. Check the whole path, not only where it lands,
  and that the new place is free too.
- A "misleads:" problem must be gone: change the picture, not only a word (a phone call reads as a call: a call bar
  with a timer and a voice wave, the words as captions, not message bubbles in a messaging screen).
- A "glance:" problem means an owner scrolling past did not get the image's point in two seconds. Make the headline
  (the two data-text lines) state the message plainly, remove or shrink whatever distracts from it, and repeat any new
  words in every caption.
- In a carousel (elements with data-slide) keep every slide's data-slide, data-start and data-duration. A "slides:"
  problem names what code measured: cut words, or enlarge the text it names. An "unreadable:" problem: make
  that text larger or darker, and cut words to give it room. A "swipe:" problem means an owner would not swipe on: on the
  cover, leave open what the next slide answers; later, cut the repeated point or change that slide's picture or layout so
  it is not the one before again. Captions repeat the cover's words, not every slide's.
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


_LONG_PATH = re.compile(r'(?<=\bd=")[^"]{400,}(?=")')
_BRAND = "assets/brand/"


def fold_drawings(page: str) -> tuple[str, dict[str, str]]:
    """The page with its long drawings named instead of written out (most of a drawn page is path data), and their text."""
    names: dict[str, str] = {}
    short = _LONG_PATH.sub(lambda m: names.setdefault(m.group(), f"[drawing {len(names) + 1}]"), page)
    return short, {name: path for path, name in names.items()}


def fix_page(claude, reel: Path, problems: list[str], still: bool = False,
             pictures: list[tuple[str, bytes]] | None = None, done: list[str] | None = None) -> list[str]:
    """One cheap Claude call (the page and captions only, not the agent's whole conversation) that returns exact edits
    for what the gate found. Applies each edit whose text occurs exactly once; returns the ones it could not apply.
    An answer that does not come (cut off on a long page, or declined) changes nothing and never loses the reel."""
    page, drawings = fold_drawings((reel / "index.html").read_text(encoding="utf-8"))
    captions = reel / "captions.json"
    texts = {"index.html": page, "captions.json": captions.read_text(encoding="utf-8") if captions.is_file() else ""}
    sentences = "\n".join(f"- {s}" for s in SENTENCES)
    shape = "carousel of 4:5 images" if 'data-slide=' in page else "4:5 image" if still else "reel"
    rest = (f"\n\nThe product's exact sentences (data-said):\n{sentences}\n\nThe screen labels (data-label): "
              + ", ".join(sorted(UI_LABELS)) + f"\n\nThis is a {shape}.\n\n"
              + f"captions.json:\n{texts['captions.json'] or '{}'}\n\n"
              + f"index.html:\n{page}")

    shown = f"The pictures above, in order: {', '.join(name for name, _ in pictures)}.\n\n" if pictures else ""
    past = "\n\nEarlier rounds:\n" + "\n".join(f"- {d}" for d in done) if done else ""

    def ask(found: list[str], effort: str, note: str = "") -> dict:
        return claude.structured(step="content.brag-fix", model=OPUS, system=FIX_SYSTEM, schema=FIX_SCHEMA, effort=effort,
                                 prompt=shown + "What code found:\n" + "\n".join(f"- {p}" for p in found) + past + note + rest,
                                 images=list(pictures or []))

    try:
        try:
            answer = ask(problems, "medium")
        except Truncated:  # too much at once: the few that matter most, those that would lose the reel first
            few = sorted(problems, key=lambda p: p.startswith(SOFT))[:3]
            answer = ask(few, "low", "\n\nMake the fewest and shortest edits that fix these.")
    except LLMError as exc:
        return [f"nothing (no answer: {exc})"]
    unapplied = []
    for edit in answer.get("edits") or []:
        name, old, new = str(edit.get("file")), str(edit.get("old", "")), str(edit.get("new", ""))
        text = texts.get(name, "")
        if not old or text.count(old) != 1:
            unapplied.append(old[:60] or "(empty)")
            continue
        changed = text.replace(old, new)
        if _BRAND in text and _BRAND not in changed:  # 30 Dec 2026: "too small to read" was fixed by deleting the logo
            unapplied.append("it would have removed the Brin mark")
            continue
        texts[name] = changed
        for drawing, path in drawings.items() if name == "index.html" else ():
            changed = changed.replace(drawing, path)
        (reel / name).write_text(changed, encoding="utf-8")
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


def locks_report(reel: Path, still: bool = False, carousel: bool = False) -> list[str]:
    """Code's own page and caption checks, as the agent runs them on itself before handing back (links stand in)."""
    problems, marks = check_page(reel / "index.html")
    problems += slides.page_problems(reel / "index.html", marks) if carousel else []
    problems += voice_problems(reel, marks)
    recent = reel.resolve().parent / RECENT_FILE
    if recent.is_file():
        found = repeat_problems([(m.kind, m.text) for m in marks], load_recent(recent.read_text(encoding="utf-8")), plan_beside(reel))
        problems += [f"repeats: {p}" for p in found]
    written = read_captions(reel)
    if not any(written.values()):
        return problems + ["reel/captions.json is missing, empty or not valid JSON."]
    found, _ = caption_problems(written, {p: "https://brinfrontdesk.com/demo" for p in cap.LINKED_PLATFORMS}, marks,
                                still or carousel)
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


def heard(made: ReelOutcome) -> dict:
    """What a finished post sounds like, for the memory of recent posts."""
    page = made.folder / "index.html"
    track = music.used(page.read_text(encoding="utf-8")) if page.is_file() else None
    return {"music": track.id if track else "", "narrated": any(n.startswith("[narrator]") for n in made.notes)}


def shown_texts(folder: Path) -> list[str]:
    """What the viewer reads, in order (for emails and the dashboard): the reel's own words and the product's."""
    try:
        return caption_texts(check_page(folder / "index.html")[1])
    except OSError:
        return []


if __name__ == "__main__":  # python -m engine.content.brag_agent locks reel [--still | --carousel]: the agent's own check
    import sys

    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "motion":
        from .editor import Studio

        made = Studio(CLI).film(template_for(Path(args[1]).resolve(), "film"), Path(args[1]).resolve().parent / "film")
        if made is None:
            sys.exit("The film could not be drafted: run the hyperframes check first.")
        frozen = ", ".join(f"{s:.1f}-{s + n:.1f}" for s, n in made.stills) or "none"
        print(f"{made.seconds:.1f} s; nothing moves at: {frozen}")
        found = Studio(CLI).clashes(template_for(Path(args[1]).resolve(), "film"), Path(args[1]).resolve().parent / "clash")
        print("\n".join([*still_problems(made), *(f"clash: {c}" for c in found.faults),
                         *(f"touching, look at it: at {t.at:.1f} s {t.what}, at {t.where}" for t in found.touches),
                         *([] if found.looked else ["clash: it could not be measured"])]) or "clean")
        sys.exit(0)
    if len(args) < 2 or args[0] != "locks":
        sys.exit("usage: python -m engine.content.brag_agent locks <reel folder> [--still | --carousel] | motion <reel folder>")
    found = locks_report(Path(args[1]), "--still" in args, "--carousel" in args)
    print("clean" if not found else "\n".join(found))
    sys.exit(1 if found else 0)
