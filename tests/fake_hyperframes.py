"""A stand-in for the HyperFrames CLI and ffprobe, for the render tests. No Chrome, no FFmpeg.

    check . --json    prints FAKE_CHECK (a JSON report), or a passing one
    render . --output X ...   writes X, or fails with FAKE_RENDER_FAIL ("partial": after writing part of X),
                              or sleeps FAKE_RENDER_SLEEP seconds first
    snapshot . --at T --no-end --output DIR --json   writes DIR/frame-00.png (one a time in T) and prints where (FAKE_SNAPSHOT_FAIL: fails)
    -v error -y -i IN ... OUT   (as ffmpeg) writes OUT
    -hide_banner ... -i IN ...  (as ffmpeg) says how loud IN is: FAKE_LOUDNESS ("level peak"), or -22.4 -4.0; a raised one -14.1 -1.5
    -v error ...      (as ffprobe) prints FAKE_PROBE, or a probe: a 1080x1350 JPEG for a .jpg, else a 1080x1920
                      h264 + aac video of FAKE_DURATION seconds

Every call appends its arguments, folder and environment switches to FAKE_LOG as one JSON line.
"""

import json
import os
import sys
import time
from pathlib import Path

args = sys.argv[1:]
if log := os.environ.get("FAKE_LOG"):
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps({"args": args, "cwd": os.getcwd(),
                            "telemetry_off": os.environ.get("HYPERFRAMES_NO_TELEMETRY") == "1",
                            "secrets": sorted(k for k in os.environ if k in ("ANTHROPIC_API_KEY", "DATABASE_URL",
                                                                             "RESEND_API_KEY"))}) + "\n")

if args[:1] == ["check"]:
    print(os.environ.get("FAKE_CHECK") or json.dumps({"ok": True, "lint": {"ok": True, "findings": []}}))
elif args[:1] == ["render"]:
    if seconds := os.environ.get("FAKE_RENDER_SLEEP"):
        time.sleep(float(seconds))
    out = Path(args[args.index("--output") + 1])
    if os.environ.get("FAKE_RENDER_FAIL"):
        if os.environ.get("FAKE_RENDER_FAIL") == "partial":  # crashed after writing part of the file
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"half a vid")
        print("Chrome crashed while capturing frame 212", file=sys.stderr)
        sys.exit(3)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b"not really a video " * 64)
elif args[:1] == ["snapshot"]:
    if os.environ.get("FAKE_SNAPSHOT_FAIL") == "1":
        print("Chrome did not start", file=sys.stderr)
        sys.exit(4)
    shots = Path(args[args.index("--output") + 1])
    shots.mkdir(parents=True, exist_ok=True)
    frames = []
    for n, at in enumerate(args[args.index("--at") + 1].split(",")):
        (shots / f"frame-{n:02}.png").write_bytes(b"not really a png " * 32)
        frames.append({"path": str(shots / f"frame-{n:02}.png"), "time": float(at)})
    print(json.dumps({"ok": True, "frames": frames}))
    if os.environ.get("FAKE_SNAPSHOT_FAIL") == "late":  # a picture written, then a crash: not to be trusted
        print("Chrome crashed after the capture", file=sys.stderr)
        sys.exit(4)
elif args[:1] == ["-hide_banner"]:
    raised = "louder" in args[args.index("-i") + 1]
    level, peak = ("-14.1 -1.5" if raised else os.environ.get("FAKE_LOUDNESS") or "-22.4 -4.0").split()
    print(f"  Integrated loudness:\n    I:         {level} LUFS\n  True peak:\n    Peak:       {peak} dBFS", file=sys.stderr)
elif args[:3] == ["-v", "error", "-y"]:
    if os.environ.get("FAKE_FFMPEG_FAIL"):
        if os.environ["FAKE_FFMPEG_FAIL"] == "partial":  # crashed after writing part of the file
            Path(args[-1]).write_bytes(b"half a file")
        print("Invalid data found when processing input", file=sys.stderr)
        sys.exit(5)
    Path(args[-1]).write_bytes(b"not really a jpg " * 48)
elif args[:1] == ["-v"] and args[-1].endswith(".jpg"):
    print(os.environ.get("FAKE_PROBE") or json.dumps({
        "streams": [{"codec_type": "video", "codec_name": "mjpeg", "width": 1080, "height": 1350, "pix_fmt": "yuvj444p"}],
        "format": {"size": "816"},
    }))
elif args[:1] == ["-v"]:
    print(os.environ.get("FAKE_PROBE") or json.dumps({
        "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "pix_fmt": "yuv420p"},
                    {"codec_type": "audio", "codec_name": "aac"}],
        "format": {"duration": os.environ.get("FAKE_DURATION", "28.3"), "size": "1216"},
    }))
else:
    print(f"unexpected call: {args}", file=sys.stderr)
    sys.exit(2)
