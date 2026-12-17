"""A live trial of the brag agent: an Agent SDK session runs /brag with the brin-reel-style skill on one idea, then code
checks the page, the captions (and the Opus review), and renders. Throwaway SQLite, nothing sent.

Usage (from the repo root, PYTHONPATH=.): python agent/trial.py . <out-dir> <idea: holidays|clinical|callbacks> [budget-usd]
Reads ANTHROPIC_API_KEY from <repo>/.env into this process only; never prints it.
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
budget = float(sys.argv[4]) if len(sys.argv) > 4 else 8.0
for line in (repo / ".env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
if not os.environ.get("ANTHROPIC_API_KEY"):
    sys.exit("ANTHROPIC_API_KEY is not in .env")

from engine.config import Settings  # noqa: E402
from engine.content.brag_agent import (  # noqa: E402
    CLI, AgentLimits, caption_problems, check_page, make_gate, prepare, read_captions, run_session, template_for,
)
from engine.content.render import HyperframesRenderer  # noqa: E402
from engine.content.storyboard_writer import links_for  # noqa: E402
from engine.db import Base  # noqa: E402
from engine.knowledge import load_knowledge_base  # noqa: E402
from engine.llm import OPUS, Claude  # noqa: E402
from engine.models import Idea  # noqa: E402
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
idea = IDEAS.get(which) or Idea(title="Closed for the holidays, the phone still rings", format="reel", stream="PP-04",
            hook="You close for the holidays. Your callers don't.",
            angle="Practices close over the holidays, but people still call to ask about prices and January "
                  "appointments. Show calls coming in while the practice is closed, the line answering from the "
                  "owner's approved answers and offering free January times, and the owner approving the request in "
                  "one click when they are back.",
            cta="Try the live demo.")

workspace = out / "ws"
today = date(2026, 12, 15)
prepare(workspace, kb, idea, today)
log_file = (out / "log.txt").open("w", encoding="utf-8")
started = time.time()


def on_log(line: str) -> None:
    log_file.write(f"[{time.time() - started:6.0f}s] {line}\n\n")
    log_file.flush()


env = {"ANTHROPIC_API_KEY": os.environ["ANTHROPIC_API_KEY"], "DISABLE_TELEMETRY": "1", "HYPERFRAMES_NO_TELEMETRY": "1",
       "DO_NOT_TRACK": "1", "HYPERFRAMES_NO_UPDATE_CHECK": "1"}
links = links_for(today, idea.stream, 0)
gate = make_gate(Claude(services), kb, links, CLI)
session = run_session(workspace, AgentLimits(budget_usd=budget), env=env, model=OPUS, on_log=on_log, gate=gate)
log_file.close()
print(f"SESSION: {session.subtype} | error {session.is_error} | turns {session.turns} | ${session.cost_usd:.2f} | "
      f"{(time.time() - started) / 60:.1f} min | gate {'PASSED' if session.passed else 'FAILED'} after {session.rounds} fix round(s)")
print("LAST GATE:", session.gate_problems or "clean")

reel = workspace / "reel"
problems, marks = check_page(reel / "index.html")
print("PAGE LOCKS:", problems or "clean")
written = read_captions(reel)
cap_problems, final = caption_problems(written, links, marks) if written else (["no captions.json"], {})
print("CAPTIONS:", cap_problems or "clean")
(out / "captions-final.json").write_text(json.dumps(final, indent=1, ensure_ascii=False), encoding="utf-8")
result = HyperframesRenderer(CLI, 2)(template_for(reel, "brag-trial"), {}, out / "brag-trial.mp4", out / "render")
print("RENDER problems:", result.problems or "none", "| notes:", len(result.notes), "| file:", out / "brag-trial.mp4")
