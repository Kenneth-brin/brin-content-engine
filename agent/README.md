# The brag agent

A Claude Agent SDK session runs the `/brag` workflow with the `brin-reel-style` skill and designs a whole reel in the
style of Kenneth's Remotion reference reel. Code then holds it to the gate every post goes through (page locks,
captions, the HyperFrames check, the Opus review) and sends what it finds back to the same session, up to two fix
rounds. Not wired into the daily flow yet.

- `skills/brin-reel-style/SKILL.md`: the style, the rules, the hand-back.
- `skills/brin-reel-style/kit/`: the reference reel rebuilt in HyperFrames (one continuous shot, navy to cream).
- `skills/brin-reel-style/patterns/`: more pieces in the same style (openers, product moments, transitions, end card).
- `skills/brin-reel-style/CLEAN.md`: the rules that prevent glitches.
- `skills/brin-reel-style/reference/`: frames of the reference reel.
- `engine/content/brag_agent.py`: the workspace, the guard, the session, the page locks, the gate.
- `trial.py`: a live trial on one idea (real Opus calls; nothing sent).

## Set up on a new machine

1. `pip install claude-agent-sdk` in the venv (not in requirements.txt yet; it brings its own Claude Code runtime).
2. The brag skill: install the brag plugin in Claude Code (`/plugin`), so it lands in `~/.claude/plugins/cache/`.
3. The HyperFrames skills brag reads: `npx --yes hyperframes@0.10.22 skills update` (installs them in
   `~/.claude/skills/`).
4. Node 22, ffmpeg and ffprobe on the path (as for the renderer).
5. `ANTHROPIC_API_KEY` in `.env` (only that one; never production values).

## Run a trial

```
PYTHONPATH=. python agent/trial.py . dry-run/trial-clinical clinical 8
```

Ideas: `holidays`, `clinical`, `callbacks`. The last argument is the spend ceiling in dollars. It writes the agent's
log (`log.txt`), its workspace (`ws/`, the reel in `ws/reel/`), the captions and `brag-trial.mp4`. On Windows, run it
from a path without spaces (for example `subst R: <repo>`), as for the render tests.

## Results so far (2026-12-15)

- Holidays: 9.6 min, $2.18, 56 turns; render QA clean; the review caught two truths (a time offered on the owner's own
  appointment, "held until you're back"), which the kit and CLEAN.md now prevent.
- Music: agent/music/library.json lists the tracks by mood; code picks one, and writes its credit into the captions
  (engine/content/music.py). Add one with agent/music/add.py.
