"""The narrator (marketing, 29 Dec 2026: "narration storytelling"; the voices are Kenneth's choice, 30 Dec).

The voice is recorded before the film is made: the director writes a line for a scene, Kokoro (a free voice model that
runs on this machine, through the HyperFrames CLI) says it, and the scenes are stretched to fit what was said. The builder
then films to real lengths. Every spoken word is also on screen, because most people watch with the sound off.

Whatever goes wrong here gives None, and the reel is made without a voice: a voice is never worth losing a post for.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from .render import RenderError, _run, command_line

log = logging.getLogger(__name__)

# name: (Kokoro voice, speed, what the director is told)
NARRATORS = {
    "heart": ("af_heart", 0.97, "a warm American woman; our voice for ordinary reels"),
    "george": ("bm_george", 0.88, "a slow, serious British man; only for a documentary or anything played far too seriously"),
}
SPEAK_TIMEOUT_S = 5 * 60  # the first line also loads the model
LEAD, TAIL = 0.25, 0.4  # quiet before and after a line inside its scene
LONGEST = 32.0
SPOKEN_WORDS_A_SECOND = 2.5


@dataclass(frozen=True)
class Line:
    file: str  # inside the reel's assets/voice
    text: str
    start: float
    seconds: float


def _length(wav: Path) -> float:
    done = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)], wav.parent, 60)
    return round(float(done.stdout.strip()), 2)


def record(board: dict, folder: Path, cli: str) -> list[float] | None:
    """Say each scene's line into folder/NN.wav. The length of each scene's line (0 for a silent scene), or None."""
    voice = NARRATORS.get(board.get("narrator") or "")
    lines = [(s.get("voice") or "").strip() for s in board["scenes"]]
    if voice is None or not any(lines):
        return None
    folder = Path(folder).resolve()
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    env = {"HYPERFRAMES_PYTHON": os.environ["HYPERFRAMES_PYTHON"]} if os.environ.get("HYPERFRAMES_PYTHON") else {}
    lengths = []
    try:
        for n, text in enumerate(lines):
            if not text:
                lengths.append(0.0)
                continue
            words, wav = folder / f"{n:02d}.txt", folder / f"{n:02d}.wav"
            words.write_text(text, encoding="utf-8")  # through a file: a line may hold quotes or start with a dash
            done = _run([*command_line(cli), "tts", "--text-file", str(words), "--voice", voice[0], "--speed", str(voice[1]),
                         "--output", str(wav)], folder, SPEAK_TIMEOUT_S, env)
            words.unlink()
            if done.returncode or not wav.is_file():
                log.warning("The narrator could not speak: %s", (done.stderr or done.stdout)[-300:])
                return None
            lengths.append(_length(wav))
    except (RenderError, OSError, ValueError) as exc:
        log.warning("The narrator could not speak: %s", exc)
        return None
    return lengths


def fit(board: dict, lengths: list[float]) -> tuple[dict, list[Line]] | None:
    """The storyboard with every scene long enough for its line, and where each line starts. A film that grows too long
    first gives up the time its scenes had to spare. None when even that is too long."""
    planned = [float(s["to"]) - float(s["from"]) for s in board["scenes"]]
    needed = [LEAD + n + TAIL if n else 0.0 for n in lengths]
    took = [max(p, n) for p, n in zip(planned, needed, strict=True)]
    if sum(took) > LONGEST:
        least = [max(n, min(p, 1.6)) for p, n in zip(planned, needed, strict=True)]
        if sum(least) > LONGEST:
            return None
        spare = (LONGEST - sum(least)) / max(sum(took) - sum(least), 1e-6)
        took = [low + (t - low) * spare for low, t in zip(least, took, strict=True)]
    scenes, lines, at = [], [], 0.0
    for n, (scene, length, said) in enumerate(zip(board["scenes"], took, lengths, strict=True)):
        end = round(at + length, 2)
        scenes.append({**scene, "from": at, "to": end})
        if said:
            lines.append(Line(f"{n:02d}.wav", scene["voice"].strip(), round(at + LEAD, 2), said))
        at = end
    return {**board, "scenes": scenes}, lines


def sheet(lines: list[Line], narrator: str) -> str:
    """VOICE.md: what the builder needs to put the voice in the film."""
    rows = "\n".join(f"| assets/voice/{line.file} | {line.start:g} | {line.seconds:g} | {line.start + line.seconds:.2f} | {line.text} |"
                     for line in lines)
    return f"""# The narrator ({narrator})

Recorded already: film to these times. One `<audio class="clip">` a line, each with its own id, `data-start` and
`data-duration` from this table, all on one `data-track-index`, `data-volume="1"`.

| File | Starts | Lasts | Ends | Says |
|---|---|---|---|---|
{rows}

- **Every spoken word is on screen while it is said,** as the film's caption line (`data-text`), word for word, in the
  film's own type and always in one place. Bring the words in with the voice: a word's moment is its share of the line's
  length. A caption may break into two short parts, one after the other.
- **The picture lands on the word that names it,** never before. Leave a breath after a joke.
- **Music sits under the voice:** `data-volume` at most 0.14 for the whole film. No sound effect on top of a word.
- No other words on screen while the narrator speaks, except what is part of the picture (a sign, a call card).
"""


def _bare(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", "", text.casefold().replace("\u2019", "'")).split())


def problems(page: str, shown: list[str], lines: list[Line]) -> list[str]:
    """Is the voice in the film, and can it be followed on mute?"""
    found = [f"{line.file} is not in the film (VOICE.md says where)" for line in lines if f"assets/voice/{line.file}" not in page]
    captions = _bare(" ".join(shown))
    missing = [line.text for line in lines if _bare(line.text) not in captions]
    return found + [f'the narrator says "{text}" but it is not on screen word for word' for text in missing]
