"""Add a track to the music library: shorten it, level it, find its beats, list it with its credit.

    python agent/music/add.py "Evening" calm                       a title from incompetech.com (Kevin MacLeod, CC BY 4.0)
    python agent/music/add.py song.mp3 calm,warm --title "Song" --artist "Name" --source "ende.app"      a file you have

Only for music that may be used commercially with a credit (CC BY 4.0). Needs ffmpeg and npx. Every track ends up 60 s
long at most and about equally loud, so the level the builder sets means the same for each. It starts where the music is
fully in, on a beat: a reel has no time for a quiet introduction. Slow music may have no beat to find: that is fine.
"""

import argparse
import json
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = "https://incompetech.com/music/royalty-free/"
LICENCE = "CC BY 4.0"
LENGTH, LOUDNESS = 60.0, -14.5  # seconds; LUFS, as brag's own five tracks are
CEILING, SQUEEZE = -1.0, 5.0  # dB: the loudest peak allowed, and how far peaks may be pressed down to get a track loud


def ffmpeg(*args: str) -> str:
    done = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-y", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)
    if done.returncode:
        raise SystemExit(f"ffmpeg failed: {done.stderr[-400:]}")
    return done.stderr


def beats(track: Path) -> tuple[int, list[float]]:
    npx = shutil.which("npx") or "npx"
    done = subprocess.run([npx, "--yes", "hyperframes@0.10.22", "beats", str(track), "--json"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", check=False)
    found = json.loads(done.stdout[done.stdout.index("{"):])
    return round(found.get("bpm") or 0), found.get("beatTimes") or []


def lifts(times: list[float], moments: list[tuple[float, float]]) -> list[float]:
    """The beats in the first 30 s where the music gets clearly louder: something comes in there."""
    def level(a: float, b: float) -> float:
        heard = [max(m, -40.0) for t, m in moments if a <= t <= b]
        return sum(heard) / len(heard) if heard else -40.0
    rises = sorted(((level(t + 0.2, t + 0.7) - level(t - 0.6, t), t) for t in times if 1 <= t <= 30), reverse=True)
    kept: list[float] = []
    for rise, t in rises:
        if rise >= 1.5 and len(kept) < 8 and all(abs(t - k) > 0.9 for k in kept):
            kept.append(round(t, 2))
    return sorted(kept)


def loudness(track: Path, *window: str) -> tuple[float, float, list[tuple[float, float]]]:
    """How loud it is, its highest peak, and how loud each moment is (a moment is the 0.4 s that ends there)."""
    log = ffmpeg(*window, "-i", str(track), "-map", "0:a:0", "-af", "ebur128=framelog=info:peak=true", "-f", "null", "-")
    moments = [(float(t), float(m)) for t, m in re.findall(r"t:\s*([\d.]+)\s.*?M:\s*(-?[\d.]+)", log)]
    return float(re.findall(r"I:\s*(-?[\d.]+) LUFS", log)[-1]), float(re.findall(r"Peak:\s*(-?[\d.]+) dBFS", log)[-1]), moments


def from_incompetech(title: str, folder: Path) -> tuple[Path, dict, int]:
    pieces = json.load(urllib.request.urlopen(SITE + "pieces.json", timeout=60))
    piece = next((p for p in pieces if p["title"].casefold() == title.casefold()), None)
    if not piece or "licenses/by/4.0" not in piece["license"]:
        raise SystemExit(f"{title}: not on incompetech.com under CC BY 4.0")
    track = folder / piece["filename"].replace("/", "-")
    if not track.is_file():
        with urllib.request.urlopen(SITE + "mp3-royaltyfree/" + urllib.parse.quote(piece["filename"]), timeout=300) as r:
            track.write_bytes(r.read())
    return track, {"title": piece["title"], "artist": "Kevin MacLeod", "source": "incompetech.com",
                   "feel": f"{piece['feel']} ({piece['instruments']})".lower()}, int(float(piece["bpm"] or 0))


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("track", help="a title on incompetech.com, or a file")
    ask.add_argument("moods", help="one or more, with commas; the first is its main mood")
    ask.add_argument("--title")
    ask.add_argument("--artist")
    ask.add_argument("--source")
    ask.add_argument("--feel", default="")
    ask.add_argument("--bpm", type=int, default=0, help="when you know it; found otherwise")
    ask.add_argument("--keep", type=Path, help="a folder to keep downloads in, and to look in first")
    ask.add_argument("--start", type=float, help="seconds into the track, instead of where the music is fully in")
    ask.add_argument("--library", type=Path, default=HERE / "library.json")
    args = ask.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        if Path(args.track).is_file():
            if not (args.title and args.artist and args.source):
                raise SystemExit("A file needs --title, --artist and --source: the credit names them.")
            source, tempo = Path(args.track), args.bpm
            about = {"title": args.title, "artist": args.artist, "source": args.source, "feel": args.feel}
        else:
            source, about, tempo = from_incompetech(args.track, args.keep or Path(tmp))
        whole, _, moments = loudness(source)
        _, times = beats(source)
        start = args.start
        if start is None:
            full = max(0.0, next((t for t, m in moments if m >= whole - 4), 0.4) - 0.4)
            start = min((b for b in times if abs(b - full) < 0.6), key=lambda b: abs(b - full), default=full)
            start = 0.0 if start < 0.15 else start
        slug = re.sub(r"[^a-z0-9]+", "-", about["title"].casefold()).strip("-")
        out = args.library.parent / f"{slug}.mp3"
        window = ("-ss", f"{start:.3f}", "-t", f"{LENGTH:g}")
        part, peak, _ = loudness(source, *window)
        gain = min(LOUDNESS - part, CEILING + SQUEEZE - peak)
        ffmpeg(*window, "-i", str(source), "-map", "0:a:0", "-map_metadata", "-1", "-af",
               f"volume={gain:.2f}dB,alimiter=limit=0.89:level=false,afade=t=in:d=0.03", "-b:a", "128k", str(out))
    now, _, moments = loudness(out)
    found, times = beats(out)
    bpm = tempo or found  # the composer knows better: the finder doubles slow music
    times = times if len(times) >= 8 else [t / 2 for t in range(2, 61)]  # no beat: any half second may still lift
    entry = {"id": slug, **about, "licence": LICENCE, "file": f"music/{out.name}", "moods": args.moods.split(","), "bpm": bpm,
             "seconds": round(moments[-1][0], 1), "beats": lifts(times, moments), "edited": True}
    raw = json.loads(args.library.read_text(encoding="utf-8")) if args.library.is_file() else {"tracks": []}
    raw["tracks"] = [t for t in raw["tracks"] if t["id"] != slug] + [entry]
    args.library.write_text(json.dumps(raw, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{entry['title']}: from {start:.1f} s, {entry['seconds']} s, {bpm} BPM (found {found}), {part} to {now} LUFS, "
          f"first second at {next(m for t, m in moments if t >= 1):.0f}, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
