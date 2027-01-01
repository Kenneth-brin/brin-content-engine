"""The music (marketing, 1 Jan 2027: "different bgm would be a vital part").

Every reel had the same five happy business beats to choose from, all from one album, and nothing knew which one the last
post used. Now agent/music/library.json lists the tracks by mood. The director names the mood, code takes a track of that
mood that the last posts did not use, and the builder gets that one track. Code also writes the credit its licence asks
for, so it is never forgotten or wrong.
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

AGENT = Path(__file__).resolve().parents[2] / "agent"
LIBRARY = AGENT / "music" / "library.json"
RESTS = 4  # a track is left alone for this many posts
LEVEL, UNDER_VOICE = 0.45, 0.14
MOODS = {
    "playful": "light and bouncy: jokes, parodies, cheerful chaos",
    "sly": "tiptoeing and dry: someone up to something, deadpan comedy",
    "tense": "waiting, a clock, a call nobody takes",
    "warm": "hopeful and human: relief, someone looked after",
    "calm": "quiet and unhurried: night, morning, a voice that needs room",
    "grand": "an orchestra taking a small thing very seriously: documentaries, epics, trailers",
    "upbeat": "a clean beat with drive: demos, lists, big words cut on the beat",
}
NEAR = {"playful": ("sly", "upbeat"), "sly": ("playful", "tense"), "tense": ("sly", "grand"), "warm": ("calm", "upbeat"),
        "calm": ("warm",), "grand": ("tense", "warm"), "upbeat": ("playful", "warm")}


@dataclass(frozen=True)
class Track:
    id: str
    title: str
    artist: str
    source: str  # where it comes from, as the credit names it
    licence: str
    file: str  # under agent/
    moods: tuple[str, ...]
    bpm: int
    seconds: float
    feel: str = ""
    beats: tuple[float, ...] = ()  # the strongest moments, for cutting on
    edited: bool = False  # shortened or levelled by us, which CC BY asks us to say

    @property
    def path(self) -> Path:
        return AGENT / self.file

    @property
    def credit(self) -> str:
        return (f"Music: {self.title} by {self.artist}, {self.source}{' (edited)' if self.edited else ''}. "
                f"{self.licence}")


@lru_cache
def library() -> tuple[Track, ...]:
    raw = json.loads(LIBRARY.read_text(encoding="utf-8"))
    return tuple(Track(**{**t, "moods": tuple(t["moods"]), "beats": tuple(t.get("beats", ()))}) for t in raw["tracks"])


def by_id(track_id: str) -> Track | None:
    return next((t for t in library() if t.id == track_id), None)


def mood_of(track_id: str) -> str:
    track = by_id(track_id)
    return track.moods[0] if track else ""


def choose(mood: str, recent: list[str], seed: str) -> Track | None:
    """A track for the mood. recent: the ids the last posts used, newest first; a track rests for RESTS posts, and a near
    mood is better than the same track again. seed: the same post always gets the same track."""
    tracks = [t for t in library() if t.path.is_file()]
    if not tracks:
        return None
    mood = mood if mood in MOODS else "upbeat"
    resting, pick = set(recent[:RESTS]), random.Random(seed)
    for near in (mood, *NEAR[mood]):
        if rested := [t for t in tracks if near in t.moods and t.id not in resting]:
            return pick.choice(rested)
    fits = [t for t in tracks if mood in t.moods] or tracks  # everything near was just used: the one used longest ago
    return max(fits, key=lambda t: recent.index(t.id) if t.id in recent else len(recent))


def sheet(track: Track, narrated: bool) -> str:
    """MUSIC.md: the film's track, for the builder."""
    beats = ", ".join(f"{b:g}" for b in track.beats)
    level = f'`data-volume="{UNDER_VOICE}"` (it sits under the narrator)' if narrated else f'`data-volume="{LEVEL}"`'
    tempo = f"{track.bpm} BPM, " if track.bpm else ""
    cut = (f"Its strongest moments are at {beats} s: put the turn, the hero moment or a cut on one." if beats
           else f"A beat lasts {60 / track.bpm:.2f} s: cut on it when it helps." if track.bpm
           else "It has no beat to cut on: let the pictures move slowly with it.")
    return f"""# The music

`assets/music/{track.path.name}`: {track.feel or ', '.join(track.moods)}. {tempo}{track.seconds:g} s long.
It was chosen for this film's mood and against what the last posts played, so use this one and no other.

- One `<audio id="bgm" class="clip">` from 0 to the end of the film, `data-fade-out="2"`, {level}.
  `data-media-start` starts it later in the track. Let it stop dead for a beat when the joke or the turn wants silence.
- {cut}
- Write no music credit in the captions: code adds the right one.
"""


# ---------------------------------------------------------------- the finished film

_AUDIO = re.compile(r"<audio\b[^>]*>", re.I)
_ROOT = re.compile(r"<[a-z]+\b[^>]*\bdata-composition-id=[^>]*>", re.I)
_VOLUME = re.compile(r"""(\bdata-volume\s*=\s*["'])([\d.]+)(["'])""", re.I)


def used(page: str) -> Track | None:
    """The library track a page plays."""
    playing = " ".join(tag for tag in _AUDIO.findall(page) if "assets/music/" in tag)
    return next((t for t in library() if t.path.name in playing), None)


def settle(page: str, track: Track, narrated: bool) -> str:
    """The page with its music in, and low enough to hear the narrator over: what code can put right, no model is paid for."""
    if not used(page) and (root := _ROOT.search(page)):
        length = re.search(r"""\bdata-duration\s*=\s*["']([\d.]+)""", root[0])
        if length:
            tag = (f'\n      <audio id="bgm-added" class="clip" src="assets/music/{track.path.name}" data-start="0" '
                   f'data-duration="{min(float(length[1]), track.seconds):g}" data-track-index="90" '
                   f'data-volume="{LEVEL}" data-fade-out="2"></audio>')
            page = page[:root.end()] + tag + page[root.end():]
    if not narrated:
        return page

    def lower(tag: re.Match) -> str:
        if "assets/music/" not in tag[0]:
            return tag[0]
        if not _VOLUME.search(tag[0]):
            return tag[0][:-1] + f' data-volume="{UNDER_VOICE}">'
        return _VOLUME.sub(lambda v: f"{v[1]}{min(float(v[2]), UNDER_VOICE):g}{v[3]}", tag[0])

    return _AUDIO.sub(lower, page)


_CREDIT = re.compile(r"^\s*music\s*:.*$", re.I | re.M)


def credited(caption: str, page: str) -> str:
    """The caption with the credit of the track the page plays, whatever the builder wrote about music."""
    if not caption.strip():
        return caption
    caption = re.sub(r"\n{3,}", "\n\n", _CREDIT.sub("", caption)).strip()
    track = used(page)
    return f"{caption}\n\n{track.credit}" if track else caption
