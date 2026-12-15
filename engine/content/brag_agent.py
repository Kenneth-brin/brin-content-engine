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
HYPERFRAMES_SKILLS = ("hyperframes", "hyperframes-cli", "hyperframes-registry", "media-use")
SKILLS = ("brag", "brin-reel-style", *HYPERFRAMES_SKILLS)
CLI = "npx --yes hyperframes@0.10.22"
MUSIC_CREDIT = "Music: Sascha Ende, ende.app (CC BY 4.0)"

# The kit's palette (measured from the reference reel) on top of the series' colours.
KIT_PALETTE = {"#4a4036", "#09111f", "#1a2448", "#111a35", "#f3efe8", "#8e9bf6", "#f9f4ef", "#1e1810", "#4156cf", "#ffffff", "#e9e4dc",
               "#6b6257", "#4a5bd0", "#4f66d9", "#1d9b55", "#17ead9", "#f4efe6", "#f1ece2", "#e7e0d2", "#3b342b", "#6078ea",
               "#000000", "#0000"}


@dataclass(frozen=True)
class AgentLimits:
    budget_usd: float = 8.0
    max_turns: int = 150
    fix_rounds: int = 2  # times the gate's findings go back to the same session


# ---------------------------------------------------------------- the workspace


def skill_sources(user_skills: Path | None = None) -> dict[str, Path]:
    """Where each skill comes from: the repo's own (agent/skills/), else the machine's (~/.claude/skills/, where
    `hyperframes skills update` installs the HyperFrames ones), else the brag plugin's install."""
    home = Path.home()
    user_skills = user_skills or home / ".claude" / "skills"
    found = {}
    for name in SKILLS:
        for candidate in (AGENT_DIR / "skills" / name, user_skills / name,
                          *sorted((home / ".claude" / "plugins" / "cache").glob(f"*/*/*/skills/{name}"))):
            if (candidate / "SKILL.md").is_file():
                found[name] = candidate
                break
    return found


def brief(kb: KnowledgeBase, idea: Idea, today: date) -> str:
    sentences = "\n".join(f"- {s}" for s in SENTENCES)
    labels = ", ".join(sorted(UI_LABELS))
    return f"""# Brief

Today is {today:%A} {today.day} {today:%B %Y} (US Central). Any date shown is in the coming weeks, on its real weekday.

## The idea marketing picked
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


def prepare(workspace: Path, kb: KnowledgeBase, idea: Idea, today: date) -> dict[str, Path]:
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
    shutil.copytree(STYLE_SKILL / "kit", workspace / "reel", ignore=shutil.ignore_patterns(".hyperframes"))
    (workspace / "BRIEF.md").write_text(brief(kb, idea, today), encoding="utf-8")
    return sources


# ---------------------------------------------------------------- the guard

_NETWORK = re.compile(r"\b(curl|wget|Invoke-WebRequest|iwr|ssh|scp|ftp|nc|git\s+(push|clone|fetch|pull))\b", re.I)
_DESTRUCTIVE = re.compile(r"rm\s+-[a-z]*r[a-z]*f?\s+(/|~|\.\.)|\bformat\b|\bshutdown\b|\bdel\s+/s|Remove-Item.*-Recurse.*\.\.|"
                          r"\bpip\s+install|\bnpm\s+(install|i)\s+-g|\bsetx?\b\s|\breg\s+(add|delete)", re.I)
_ABSOLUTE = re.compile(r"(?<![\w.])(?:[A-Za-z]:[\\/]|/[a-z]/|~[\\/])[^\s'\"]*")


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
and reel/captions.json and reel/NOTES.md are written, stop."""


FIX_PROMPT = """Code checked reel/ after you stopped, with the same gate every post goes through, and it found these
problems:

{problems}

Fix every one of them in reel/ (and reel/captions.json where a caption is named), keeping everything else that works.
Then run the check again, look at the frames you changed, and stop."""


@dataclass
class SessionResult:
    cost_usd: float = 0.0
    turns: int = 0
    is_error: bool = False
    subtype: str = ""
    passed: bool = False  # the gate passed (always False without a gate)
    gate_problems: list[str] = field(default_factory=list)  # what the last gate round found
    rounds: int = 0  # fix rounds used
    log: list[str] = field(default_factory=list)


async def _run_session(workspace: Path, limits: AgentLimits, env: dict[str, str], model: str,
                       on_log: Callable[[str], None], gate: Callable[[Path], list[str]] | None) -> SessionResult:
    from claude_agent_sdk import AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient, ResultMessage, TextBlock, ToolUseBlock

    options = ClaudeAgentOptions(
        cwd=str(workspace), model=model, skills=list(SKILLS), setting_sources=["project"],
        tools=["Read", "Write", "Edit", "Glob", "Grep", "Bash", "Skill", "TodoWrite"],
        permission_mode="default", can_use_tool=guard(workspace), max_budget_usd=limits.budget_usd,
        max_turns=limits.max_turns, effort="high", env=env,
    )
    result = SessionResult()

    def note(line: str) -> None:
        result.log.append(line)
        on_log(line)

    async def listen(client) -> None:
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock) and block.text.strip():
                        note(block.text.strip())
                    elif isinstance(block, ToolUseBlock):
                        detail = block.input.get("command") or block.input.get("file_path") or block.input.get("skill") or ""
                        note(f"[{block.name}] {str(detail)[:200]}")
            elif isinstance(message, ResultMessage):
                # Each query reports its own cost; the session's is their sum.
                result.cost_usd += float(message.total_cost_usd or 0)
                result.turns += int(message.num_turns or 0)
                result.is_error = bool(message.is_error)
                result.subtype = str(message.subtype or "")

    async with ClaudeSDKClient(options=options) as client:
        await client.query(PROMPT)
        await listen(client)
        while gate is not None and not result.is_error:
            problems = await asyncio.to_thread(gate, workspace / "reel")
            result.gate_problems = problems
            note(f"[gate after round {result.rounds}] " + ("passed" if not problems else "; ".join(problems)))
            if not problems:
                result.passed = True
                break
            if result.rounds >= limits.fix_rounds or result.cost_usd >= limits.budget_usd:
                break
            result.rounds += 1
            await client.query(FIX_PROMPT.format(problems="\n".join(f"- {p}" for p in problems)))
            await listen(client)
    return result


def run_session(workspace: Path, limits: AgentLimits | None = None, env: dict[str, str] | None = None,
                model: str = OPUS, on_log: Callable[[str], None] = lambda line: None,
                gate: Callable[[Path], list[str]] | None = None) -> SessionResult:
    return asyncio.run(_run_session(workspace, limits or AgentLimits(), env or {}, model, on_log, gate))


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


def caption_problems(written: dict[str, str], links: dict[str, str], marks: list[Mark]) -> tuple[list[str], dict[str, str]]:
    final = cap.fill_links(written, links)
    problems = cap.draft_problems(written) or cap.final_problems(final, caption_texts(marks), list(SENTENCES))
    return problems, final


def template_for(reel: Path, piece_id: str) -> Template:
    return Template(id=piece_id, format="reel", folder=reel, scenes=0, description="A reel the brag agent designed.",
                    accepted_warnings=ACCEPTED_WARNINGS)


def read_captions(reel: Path) -> dict[str, str]:
    try:
        data = json.loads((reel / "captions.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {p: str(data.get(p, "")).strip() for p in cap.PLATFORMS}


def make_gate(claude, kb: KnowledgeBase, links: dict[str, str], cli: str = CLI, studio=None) -> Callable[[Path], list[str]]:
    """The gate every post goes through, for a reel the agent made: code's locks on the page, the captions' rules, the
    HyperFrames check, then the Opus review. Returns the problems (empty: it passes)."""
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
            found, final = caption_problems(written, links, marks)
            problems += [f"captions: {p}" for p in found]
        if not problems:
            check, _ = studio.check(template_for(reel, "gate"))
            problems += [f"check: {p}" for p in check]
        if not problems:
            verdict = claude.structured(step="content.review", model=OPUS, system=REVIEW_SYSTEM,
                                        prompt=review_prompt(kb, [m.text for m in marks], final),
                                        schema=REVIEW_SCHEMA, effort=REVIEW_EFFORT)
            listed = [str(x) for x in verdict.get("problems") or [] if str(x).strip()]
            if verdict.get("passes") is not True or listed:
                problems += [f"review: {x}" for x in listed] or ["review: failed without a reason"]
        return problems

    return gate
