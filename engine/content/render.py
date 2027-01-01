"""Template fill, render and automatic QA (PLAN.md, Topic 4). Plain code: no LLM, nothing paid.

For one piece, in a fresh work folder:
  1. copy the template and write the day's text into the copy, both as the
     variables' defaults and as the text in the page, so the check below
     sees exactly what will be rendered;
  2. `hyperframes check`: any error fails the piece, and so does any layout
     warning the template has not been reviewed for (text that no longer
     fits or leaves the safe area);
  3. `hyperframes render` with the same values as a strict variables file;
  4. ffmpeg raises the sound to how loud social videos are (the picture is not touched; if this fails, the video stays
     as it was);
  5. ffprobe: the poster's and the template's numbers (size, codecs, length,
     sound).

A crash or a timeout is a RenderError (worth one more try); problems found
by the check or the probe are QA problems (deterministic: the same text
would fail again).
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .templates import Template

HYPERFRAMES_VERSION = "0.10.22"  # the same pin as reels/*/package.json
RENDER_TIMEOUT_S = 25 * 60
# A 60 fps film is twice the work: on a small server it gets this long, then is rendered at 30 fps instead of failing.
SMOOTH_TIMEOUT_S = 15 * 60
PLAIN_TIMEOUT_S = 20 * 60
CHECK_TIMEOUT_S = 10 * 60
# The platforms we post to: Instagram and Facebook reels (LinkedIn draws nothing over the video). TikTok's wider
# right rail is not ours, so its zone (which pushed every reel 60 px left of centre) is not checked.
SAFE_ZONE = "reels"
PROBE_TIMEOUT_S = 60
SOUND_TIMEOUT_S = 3 * 60
# The mix leaves room for a voice, so finished reels came out near -22 LUFS, far quieter than what plays around them.
LOUD = -14.0  # LUFS, the usual level on social platforms
PEAK = -1.5  # dBFS: no moment goes above this
SQUEEZE = 7.0  # dB: how far the loudest moments may be pressed down to get there; a reel with sharp sounds stays a little quieter
SILENT = -50.0  # LUFS: nothing worth raising, only noise
# What a template folder holds that a render needs; previews, renders and caches stay behind.
COPIED = ("index.html", "hyperframes.json", "meta.json", "package.json", "assets")
# The CLI quietly: no usage reports, no update checks, no installs at render time.
QUIET_ENV = {"HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_NO_UPDATE_CHECK": "1",
             "HYPERFRAMES_NO_AUTO_INSTALL": "1", "HYPERFRAMES_NO_OPTIONAL_INSTALL": "1"}
# Only what the CLI, Node, npm and Chrome need from the worker's environment: never its keys or database address.
PASSED_ENV = ("PATH", "HOME", "USER", "LANG", "LC_ALL", "TZ", "TMPDIR", "TEMP", "TMP", "XDG_CACHE_HOME",
              "XDG_CONFIG_HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR",
              "COMSPEC", "PATHEXT", "PROGRAMFILES", "PROGRAMDATA", "NODE_PATH", "NODE_OPTIONS", "NPM_CONFIG_CACHE",
              "NPM_CONFIG_PREFIX", "PUPPETEER_CACHE_DIR")
# A check that could not run its browser says so with these codes: the machine's trouble, not the piece's.
CHECK_INFRA_CODES = {"check_deadline", "check_budget_reached", "check_runtime_failure", "media_copies_unfinished"}
MAX_VIDEO_BYTES = 100 * 1024 * 1024
MAX_IMAGE_BYTES = 8 * 1024 * 1024  # Instagram's limit, the poster's lowest (Facebook allows 10 MB)
MIN_SECONDS, MAX_SECONDS = 3, 15 * 60  # the poster's video limits


class RenderError(RuntimeError):
    """The renderer crashed or timed out: worth one more try."""


class RenderTimeout(RenderError):
    """It ran out of time."""


@dataclass
class Rendered:
    path: Path
    sha256: str = ""
    problems: list[str] = field(default_factory=list)  # QA failures: the piece must not be posted
    notes: list[str] = field(default_factory=list)  # warnings worth knowing, not failures
    probe: dict = field(default_factory=dict)


# ---------------------------------------------------------------- the day's text in a copy of the template

_VARIABLES = re.compile(r"data-composition-variables='(.*?)'", re.DOTALL)


def bake(page: Path, values: dict[str, str]) -> None:
    """Write the values into the page: the declared defaults, and the text of every element showing them."""
    text = page.read_text(encoding="utf-8")
    match = _VARIABLES.search(text)
    declared = json.loads(html.unescape(match.group(1)))
    known = {v["id"] for v in declared}
    if unknown := sorted(set(values) - known):
        raise ValueError(f"The template has no slot for: {', '.join(unknown)}")
    for v in declared:
        if v["id"] in values:
            v["default"] = values[v["id"]]
    attribute = html.escape(json.dumps(declared, ensure_ascii=False), quote=True)
    text = text[:match.start(1)] + attribute + text[match.end(1):]
    for slot, value in values.items():
        pattern = re.compile(rf'(data-var-text="{re.escape(slot)}"[^>]*>)[^<]*(<)')
        shown = html.escape(value, quote=False)
        text = pattern.sub(lambda m, shown=shown: m.group(1) + shown + m.group(2), text)
    page.write_text(text, encoding="utf-8")


def prepare(template: Template, values: dict[str, str], work: Path) -> Path:
    project = work / "project"
    project.mkdir(parents=True)
    for name in COPIED:
        source = template.folder / name
        if source.is_dir():
            shutil.copytree(source, project / name)
        elif source.exists():
            shutil.copy2(source, project / name)
    bake(project / "index.html", values)
    (work / "variables.json").write_text(json.dumps(values, ensure_ascii=False), encoding="utf-8")
    return project


# ---------------------------------------------------------------- running the CLI


def command_line(command: str) -> list[str]:
    """Split a configured command; on Windows also drop quotes around a path and find npx.cmd and the like."""
    parts = shlex.split(command, posix=os.name != "nt")
    if os.name == "nt":
        parts = [part[1:-1] if len(part) > 1 and part[0] == part[-1] == '"' else part for part in parts]
    if parts and (found := shutil.which(parts[0])):
        parts[0] = found
    return parts


def _env(extra: dict[str, str] | None = None) -> dict[str, str]:
    return {**{k: v for k, v in os.environ.items() if k.upper() in PASSED_ENV}, **QUIET_ENV, **(extra or {})}


def _kill_tree(process: subprocess.Popen) -> None:
    """Stop the command and everything it started (Chrome, FFmpeg), not just the command itself."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, timeout=30)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    process.kill()


def _run(command: list[str], cwd: Path, timeout: int, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    try:
        process = subprocess.Popen(command, cwd=cwd, env=_env(extra_env), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, encoding="utf-8", errors="replace", **group)
    except OSError as exc:
        raise RenderError(f"Could not run {command[0]}: {exc}") from None
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(process)
        try:
            process.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            pass
        limit = f"{timeout // 60} minutes" if timeout >= 120 else f"{timeout} seconds"
        raise RenderTimeout(f"{' '.join(command[-3:])} took longer than {limit}; it and everything it started were stopped.") from None
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def _tail(text: str, lines: int = 12) -> str:
    return "\n".join((text or "").strip().splitlines()[-lines:])


def check_could_not_run(report: dict) -> str | None:
    """Why the check could not look at the page (Chrome did not start, a deadline passed), or None."""
    codes = [f.get("code") for body in report.values() if isinstance(body, dict)
             for f in body.get("findings") or [] if f.get("code") in CHECK_INFRA_CODES]
    if report.get("browserSkipped") or codes:
        return ", ".join(codes) or "the browser part was skipped"
    return None


def check_problems(report: dict, template: Template) -> tuple[list[str], list[str]]:
    """(problems, notes) from a `hyperframes check --json` report."""
    problems, notes = [], []
    for section, body in report.items():
        if not isinstance(body, dict):
            continue
        for f in body.get("findings") or []:
            code, selector, severity = f.get("code", "?"), f.get("selector", ""), f.get("severity", "")
            line = " ".join(part for part in (section, code, selector) if part) + f": {f.get('message', '')}"
            accepted = (code, "*") in template.accepted_warnings or (code, selector) in template.accepted_warnings
            if severity == "error" or (severity == "warning" and section == "layout" and not accepted):
                problems.append(line)
            elif severity == "warning" and not accepted:
                notes.append(line)
    if report.get("ok") is False and not problems:
        problems.append("The check failed without naming a finding.")
    return problems, notes


def probe_problems(probe: dict, template: Template, size: int) -> list[str]:
    streams = probe.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    if template.format == "image":
        return image_problems(video, template, size)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float((probe.get("format") or {}).get("duration") or 0)
    problems = []
    if (video.get("width"), video.get("height")) != (1080, 1920):
        problems.append(f"The video is {video.get('width')}x{video.get('height')}, not 1080x1920.")
    if video.get("codec_name") != "h264" or video.get("pix_fmt") != "yuv420p":
        problems.append(f"The video is {video.get('codec_name')} {video.get('pix_fmt')}, not h264 yuv420p.")
    if audio is None or audio.get("codec_name") != "aac":
        problems.append("The video has no AAC sound track.")
    if abs(duration - template.duration) > 0.2:
        problems.append(f"The video lasts {duration:.2f} s; the template lasts {template.duration:.2f} s.")
    if not MIN_SECONDS <= duration <= MAX_SECONDS:
        problems.append(f"The video lasts {duration:.2f} s; the poster takes {MIN_SECONDS} s to {MAX_SECONDS // 60} min.")
    if size > MAX_VIDEO_BYTES:
        problems.append(f"The video is {size / 1048576:.0f} MB; the most is {MAX_VIDEO_BYTES // 1048576} MB.")
    return problems


def image_problems(picture: dict, template: Template, size: int) -> list[str]:
    problems = []
    if (picture.get("width"), picture.get("height")) != (template.width, template.height):
        problems.append(f"The picture is {picture.get('width')}x{picture.get('height')}, not "
                        f"{template.width}x{template.height}.")
    if picture.get("codec_name") != "mjpeg":
        problems.append(f"The picture is {picture.get('codec_name')}, not a JPG (Instagram takes only JPG).")
    if size > MAX_IMAGE_BYTES:
        problems.append(f"The picture is {size / 1048576:.1f} MB; Instagram takes up to {MAX_IMAGE_BYTES // 1048576} MB.")
    if size <= 0:
        problems.append("The picture file is empty.")
    return problems


@dataclass
class HyperframesRenderer:
    """The real renderer: the HyperFrames CLI (a reel rendered, or one still taken for an image and made a JPG by
    FFmpeg), then ffprobe."""

    command: str = "hyperframes"  # e.g. "npx --yes hyperframes@0.10.22" on a laptop
    workers: int = 2  # each is a Chrome process (~256 MB): keep it small on a small server
    ffprobe: str = "ffprobe"
    ffmpeg: str = "ffmpeg"
    extra_env: dict[str, str] = field(default_factory=dict)  # set on purpose; nothing else is passed through

    def __call__(self, template: Template, values: dict[str, str], out: Path, work: Path) -> Rendered:
        # Absolute: the CLI runs inside the project folder and would read a relative path from there.
        out, work = Path(out).resolve(), Path(work).resolve()
        cli = command_line(self.command)
        project = prepare(template, values, work)
        problems, notes = self._check(cli, template, project)
        if problems:
            return Rendered(out, problems=problems, notes=notes)
        out.parent.mkdir(parents=True, exist_ok=True)
        if template.format == "image":
            self._stills(cli, project, work, [(template.still_at, out)])
        else:
            command = [*cli, "render", ".", "--output", str(out), "--variables-file", str(work / "variables.json"),
                       "--strict-variables", "--strict", "--quality", "looks", "--workers", str(self.workers)]
            smooth = 'data-fps="60"' in (project / "index.html").read_text(encoding="utf-8")
            try:
                rendered = _run(command, project, SMOOTH_TIMEOUT_S if smooth else RENDER_TIMEOUT_S, self.extra_env)
            except RenderTimeout:
                if not smooth:
                    raise
                notes.append(f"Rendered at 30 frames a second: 60 took longer than {SMOOTH_TIMEOUT_S // 60} minutes here.")
                rendered = _run([*command, "--fps", "30"], project, PLAIN_TIMEOUT_S, self.extra_env)
            if rendered.returncode != 0 or not out.is_file():
                raise RenderError(f"The render failed (exit {rendered.returncode}):\n"
                                  f"{_tail(rendered.stderr or rendered.stdout)}")
            if said := self._louder(project, out, work):
                notes.append(said)
        return self._probed(template, project, out, notes)

    def slides(self, template: Template, out: Path, work: Path) -> list[Rendered]:
        """A carousel (one second of the page a slide): <out>-1.jpg, <out>-2.jpg... in order, each checked like an image."""
        out, work = Path(out).resolve(), Path(work).resolve()
        cli = command_line(self.command)
        project = prepare(template, {}, work)
        problems, notes = self._check(cli, template, project)
        if problems:
            return [Rendered(out, problems=problems, notes=notes)]
        out.parent.mkdir(parents=True, exist_ok=True)
        shots = [(n - 0.5, out.with_name(f"{out.stem}-{n}.jpg")) for n in range(1, round(template.duration) + 1)]
        self._stills(cli, project, work, shots)
        return [self._probed(template, project, path, notes if n == 0 else []) for n, (_, path) in enumerate(shots)]

    def _check(self, cli: list[str], template: Template, project: Path) -> tuple[list[str], list[str]]:
        checked = _run([*cli, "check", ".", "--json", f"--safe-zone={SAFE_ZONE}"], project, CHECK_TIMEOUT_S, self.extra_env)
        try:
            report = json.loads(checked.stdout)
        except json.JSONDecodeError:
            raise RenderError(f"The check gave no report (exit {checked.returncode}):\n{_tail(checked.stderr)}") from None
        if trouble := check_could_not_run(report):
            raise RenderError(f"The check could not run its browser: {trouble}")
        return check_problems(report, template)

    def _louder(self, project: Path, out: Path, work: Path) -> str:
        """Raise the finished video's sound to LOUD, the picture copied as it is. Says what it did, for the piece's notes.
        Never a reason to lose a post: when anything goes wrong, the video is left as it was."""
        try:
            level, peak = self._loudness(project, out)
            if level <= SILENT:
                return "The sound was left as it is: the video is silent."
            gain = min(LOUD - level, PEAK + SQUEEZE - peak)
            if abs(gain) < 1:
                return ""
            louder = work / "louder.mp4"
            # Limited at four times the rate, where peaks between two samples show; 0.3 dB under PEAK, as AAC adds a little.
            sound = (f"volume={gain:.2f}dB,aresample=192000,alimiter=limit={10 ** ((PEAK - 0.3) / 20):.3f}:level=false:attack=5:release=80,"
                     "aresample=48000")
            made = _run([*command_line(self.ffmpeg), "-v", "error", "-y", "-i", str(out), "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                         "-af", sound, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(louder)],
                        project, SOUND_TIMEOUT_S, self.extra_env)
            if made.returncode != 0 or not louder.is_file() or not louder.stat().st_size:
                raise RenderError(_tail(made.stderr, 2) or f"exit {made.returncode}")
            now, _ = self._loudness(project, louder)
            shutil.move(louder, out)
            return f"Sound raised from {level:.1f} to {now:.1f} LUFS." if gain > 0 else f"Sound lowered from {level:.1f} to {now:.1f} LUFS."
        except (RenderError, OSError) as exc:
            return f"The sound was left as it is: {exc}"

    def _loudness(self, project: Path, video: Path) -> tuple[float, float]:
        """How loud a video is (LUFS) and its highest peak (dBFS)."""
        heard = _run([*command_line(self.ffmpeg), "-hide_banner", "-nostats", "-i", str(video), "-map", "0:a:0", "-af",
                      "ebur128=peak=true", "-f", "null", "-"], project, SOUND_TIMEOUT_S, self.extra_env)
        level = re.findall(r"^\s*I:\s*(-?[\d.]+|-inf) LUFS", heard.stderr or "", re.M)
        peak = re.findall(r"^\s*Peak:\s*(-?[\d.]+|-inf) dBFS", heard.stderr or "", re.M)
        if heard.returncode != 0 or not level or not peak:
            raise RenderError("its loudness could not be measured")
        return float(level[-1]), float(peak[-1])

    def _probed(self, template: Template, project: Path, out: Path, notes: list[str]) -> Rendered:
        probed = _run([*command_line(self.ffprobe), "-v", "error", "-show_entries",
                       "stream=codec_type,codec_name,width,height,pix_fmt:format=duration,size", "-of", "json", str(out)],
                      project, PROBE_TIMEOUT_S, self.extra_env)
        if probed.returncode != 0:
            raise RenderError(f"ffprobe could not read the video:\n{_tail(probed.stderr)}")
        try:
            probe = json.loads(probed.stdout)
            if template.format != "image":  # a still has no length to read
                float((probe.get("format") or {}).get("duration") or 0)
        except (json.JSONDecodeError, ValueError, AttributeError):
            raise RenderError(f"ffprobe gave no readable answer: {probed.stdout[:200]!r}") from None
        result = Rendered(out, sha256=sha256(out), notes=notes, probe=probe)
        result.problems = probe_problems(probe, template, out.stat().st_size)
        return result

    def _stills(self, cli: list[str], project: Path, work: Path, shots: list[tuple[float, Path]]) -> None:
        """A picture of the page at each moment, as high-quality JPGs."""
        taken = _run([*cli, "snapshot", ".", "--at", ",".join(str(at) for at, _ in shots), "--no-end", "--output", str(work / "still"),
                      "--json"], project, CHECK_TIMEOUT_S, self.extra_env)
        pngs = _stills_of(taken.stdout)
        if taken.returncode != 0 or len(pngs) != len(shots) or not all(png.is_file() for png in pngs):
            raise RenderError(f"The picture was not taken (exit {taken.returncode}):\n{_tail(taken.stderr or taken.stdout)}")
        for png, (_, out) in zip(pngs, shots, strict=True):
            made = _run([*command_line(self.ffmpeg), "-v", "error", "-y", "-i", str(png), "-frames:v", "1", "-q:v", "2",
                         str(out)], project, PROBE_TIMEOUT_S, self.extra_env)
            if made.returncode != 0 or not out.is_file():
                raise RenderError(f"The picture could not be made a JPG (exit {made.returncode}):\n{_tail(made.stderr)}")


def _stills_of(report: str) -> list[Path]:
    """The pictures taken, in the order of their moments."""
    try:
        return [Path(f["path"]) for f in sorted(json.loads(report)["frames"], key=lambda f: f["time"])]
    except (json.JSONDecodeError, KeyError, TypeError):
        return []


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()
