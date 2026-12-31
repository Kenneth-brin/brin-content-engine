"""A live trial of the brag agent: an Agent SDK session runs /brag with the brin-reel-style skill on one idea, then code
checks the page, the captions (and the Opus review), and renders. Throwaway SQLite, nothing sent.

Usage (from the repo root, PYTHONPATH=.):
    python agent/trial.py <repo with .env> <out-dir> <idea: holidays|clinical|callbacks, or ideas.json:N> [ceiling-usd] [--still | --carousel]
--still makes a 4:5 feed image instead of a reel, --carousel 5 to 8 of them told in order. It runs make_reel, exactly what the daily flow runs: the build,
then the gate and the cheap fix rounds. Reads ANTHROPIC_API_KEY from <repo>/.env into this process only; never prints it.
"""

import dataclasses
import json
import os
import sys
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

repo, out = Path(sys.argv[1]), Path(sys.argv[2])
which = sys.argv[3]
carousel, voice = "--carousel" in sys.argv, "--voice" in sys.argv
still = carousel or "--still" in sys.argv
numbers = [a for a in sys.argv[4:] if not a.startswith("--")]
budget = float(numbers[0]) if numbers else (2.5 if carousel else 2.0 if still else 3.0)
for line in (repo / ".env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
if not os.environ.get("ANTHROPIC_API_KEY"):
    sys.exit("ANTHROPIC_API_KEY is not in .env")

from engine.config import Settings  # noqa: E402
from engine.content.brag_agent import (  # noqa: E402
    CLI, agent_env, make_reel, template_for,
)
from engine.content.render import HyperframesRenderer  # noqa: E402
from engine.content.storyboard_writer import links_for  # noqa: E402
from engine.content import director, openings  # noqa: E402
from engine.content.variety import load  # noqa: E402
from engine.db import Base  # noqa: E402
from engine.knowledge import load_knowledge_base  # noqa: E402
from engine.llm import Claude  # noqa: E402
from engine.models import Idea, UsageEntry  # noqa: E402
from sqlalchemy import select  # noqa: E402
from engine.services import build_services  # noqa: E402

out.mkdir(parents=True, exist_ok=True)
settings = dataclasses.replace(
    Settings.from_env({k: v for k, v in os.environ.items() if k in ("ANTHROPIC_API_KEY",)}),
    database_url=f"sqlite:///{(out / 'trial.db').as_posix()}", monthly_spend_cap_usd=Decimal("3"),
)
services = build_services(settings)
Base.metadata.create_all(services.engine)
kb = load_knowledge_base(settings.knowledge_base_path)

IDEAS = {
    "clinical": Idea(title="It will not guess on a clinical question", format="reel", stream="PP-02",
                     hook="Afraid it will give medical advice?",
                     angle="Owners worry a virtual assistant will answer a clinical question and put the practice at "
                           "risk. Show a caller asking something clinical, the line refusing in its own fixed words "
                           "and passing it to the team, and the owner seeing that call with its recommended next step.",
                     cta="Try the live demo."),
    "callbacks": Idea(title="No more calling people back blind", format="reel", stream="PP-03",
                      hook="Voicemail with no name and no number?",
                      angle="Practices spend mornings returning voicemails with no name or number. Show calls arriving "
                            "on the owner's Calls list with who called and what they wanted, the line telling every "
                            "caller it is a virtual assistant and that the call is transcribed, and the owner knowing "
                            "exactly who to call back first.",
                      cta="Try the live demo."),
}
idea, recent = IDEAS.get(which), []
if ".json:" in which:  # an idea the ideas step wrote: {"ideas": [...], "recent": [...]}, N counts from 0
    source, n = which.rsplit(":", 1)
    given = json.loads(Path(source).read_text(encoding="utf-8"))
    idea, recent = Idea(**given["ideas"][int(n)]), load(json.dumps(given["recent"]))
    if board := (given.get("boards") or {}).get(n):  # a storyboard already written and read: film that one
        director.storyboard = lambda *args, **kwargs: board
        openings.openings = lambda *args, **kwargs: []
idea = idea or Idea(title="Closed for the holidays, the phone still rings", format="reel", stream="PP-04",
            hook="You close for the holidays. Your callers don't.",
            angle="Practices close over the holidays, but people still call to ask about prices and January "
                  "appointments. Show calls coming in while the practice is closed, the line answering from the "
                  "owner's approved answers and offering free January times, and the owner approving the request in "
                  "one click when they are back.",
            cta="Try the live demo.")

workspace = out / "ws"
today = date.today()
log_file = (out / "log.txt").open("w", encoding="utf-8")
started = time.time()


def on_log(line: str) -> None:
    log_file.write(f"[{time.time() - started:6.0f}s] {line}\n\n")
    log_file.flush()


claude = Claude(services)
links = links_for(today, idea.stream, 0)
made = make_reel(claude, kb, idea, workspace, today, links, budget, agent_env(os.environ["ANTHROPIC_API_KEY"]),
                 on_log=on_log, cli=CLI, still=still, recent=recent, voice=voice, carousel=carousel)
log_file.close()
review = float(sum(u.cost_usd for u in services.sessions().scalars(select(UsageEntry))))  # the review and fixes
print(f"{'CAROUSEL' if carousel else 'IMAGE' if still else 'REEL'}: {made.status} | agent ${made.cost_usd:.2f} + review/fixes ${review:.2f} = "
      f"${made.cost_usd + review:.2f} | {(time.time() - started) / 60:.1f} min")
print("NOTES:", *made.notes, sep="\n  ")
if made.status != "passed":
    sys.exit("NOT MADE: " + made.reason)
(out / "captions-final.json").write_text(json.dumps(made.captions, indent=1, ensure_ascii=False), encoding="utf-8")
if carousel:
    from engine.content.brag_agent import check_page
    from engine.content.carousel import alt_texts
    made_slides = HyperframesRenderer(CLI, 2).slides(template_for(made.folder, "slide", still), out / "slide.jpg", out / "render")
    alts = alt_texts(check_page(made.folder / "index.html")[1])
    (out / "alt-texts.json").write_text(json.dumps(alts, indent=1, ensure_ascii=False), encoding="utf-8")
    print("SLIDES:", *(f"{s.path.name}: {s.problems or 'fine'}" for s in made_slides), sep="\n  ")
    sys.exit(0)
target = out / ("brag-trial.jpg" if still else "brag-trial.mp4")
result = HyperframesRenderer(CLI, 2)(template_for(made.folder, "brag-trial", still), {}, target, out / "render")
print("RENDER problems:", result.problems or "none", "| notes:", len(result.notes), "| file:", target)
