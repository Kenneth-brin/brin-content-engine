"""Small commands for whoever runs the engine.

    python -m engine status    pause switch, this month's spend, recent runs
    python -m engine pause     stop all scheduled jobs until resumed
    python -m engine resume
    python -m engine check-kb  load the knowledge base and report what it found
    python -m engine tick      one worker tick now: due jobs, suggestions, the day's pick (needs RUN_JOBS=1)
    python -m engine research-now [--again]   run today's research now (paid: needs RESEARCH_OPTIONS,
                                       ANTHROPIC_API_KEY and MONTHLY_SPEND_CAP_USD). Once a day unless
                                       --again; the day's ceiling per option is shared with the scheduled run.
    python -m engine research-report [--days 7]   option A vs option B for the last N days
    python -m engine render-test [--out FILE]   render each template (reels and images) with its own text and
                                       run the automatic QA (free; needs the HyperFrames CLI, FFmpeg and ffprobe)
"""

from __future__ import annotations

import argparse
import getpass
import sys

from sqlalchemy import select

from . import costs, state
from .knowledge import load_knowledge_base
from .models import JobRun, utcnow
from .config import Settings, SettingsError
from .services import get_services


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m engine")
    parser.add_argument(
        "command",
        choices=("status", "pause", "resume", "check-kb", "check-settings", "tick", "research-now", "research-report",
                 "render-test"),
    )
    parser.add_argument("--days", type=int, default=7, help="research-report: how many days back")
    parser.add_argument("--again", action="store_true", help="research-now: run even if today was already researched")
    parser.add_argument("--out", help="render-test: where to keep the video (default: a temporary folder)")
    args = parser.parse_args(argv)

    if args.command == "check-settings":  # start.sh runs this first, so bad settings stop the service at once
        try:
            settings = Settings.from_env()
        except SettingsError as exc:  # names the setting, never its value
            print(f"Settings problem: {exc}", file=sys.stderr)
            return 1
        jobs = "on" if settings.run_jobs else "off"
        research = ",".join(settings.research_options) or "off"
        ideas = "on" if settings.ideas_enabled else "off"
        content = "on" if settings.content_enabled else "off"
        drive = "on" if settings.drive_ready else "off"
        print(f"Settings OK. Jobs {jobs}, research {research}, ideas {ideas}, content {content}, "
              f"poster hand-off {drive}, email {settings.mail_backend}.")
        return 0

    if args.command == "render-test":  # no database needed: CI runs it inside the built image
        return _render_test(Settings.from_env(), args.out)

    services = get_services()

    if args.command == "check-kb":
        kb = load_knowledge_base(services.settings.knowledge_base_path)
        print(f"{kb.title}: {len(kb.pain_points)} pain points")
        for pp in kb.pain_points:
            print(f"  {pp.id} [{pp.severity}] {pp.title} ({len(pp.search_phrases)} search phrases)")
        return 0

    if args.command == "tick":
        if not services.settings.run_jobs:
            print("RUN_JOBS is not 1, so nothing runs.")
            return 1
        from .tick import run_tick

        for line in run_tick(services, utcnow()):
            print(line)
        return 0

    if args.command == "research-now":
        from .research.run import run_research

        if not services.settings.research_options:
            print("RESEARCH_OPTIONS is not set (A, B or A,B), so research is off.")
            return 1
        print(run_research(services, again=args.again))
        return 0

    if args.command == "research-report":
        from .research.report import report
        from .schedule import today

        with services.sessions() as session:
            print(report(session, max(1, args.days), today(costs.utcnow())))
        return 0

    with services.sessions() as session:
        if args.command in ("pause", "resume"):
            state.set_paused(session, args.command == "pause", by=f"cli:{getpass.getuser()}")
            print("Paused: no scheduled job runs until resumed." if args.command == "pause" else "Resumed.")
            return 0
        month = costs.month_key(costs.utcnow())
        cap = services.settings.monthly_spend_cap_usd
        print(f"Paused: {'yes' if state.is_paused(session) else 'no'}")
        print(f"Jobs enabled (RUN_JOBS): {'yes' if services.settings.run_jobs else 'no'}")
        print(f"Email: {'sent through Resend' if services.settings.mail_backend == 'resend' else 'written to a folder, not sent'}")
        print(f"Spend {month}: ${costs.month_to_date(session, month):.2f} of " + (costs.usd(cap) if cap else "no cap set"))
        options = services.settings.research_options
        print(f"Research: {'options ' + ','.join(options) if options else 'off (RESEARCH_OPTIONS not set)'}")
        for run in session.scalars(select(JobRun).order_by(JobRun.started_at.desc()).limit(10)):
            print(f"  {run.run_date} {run.job}: {run.status}. {run.detail or ''}")
    return 0



def _render_test(settings: Settings, out: str | None) -> int:
    """Render every template, reels and images, with its declared text, through the same check, render and probe
    as a piece."""
    import tempfile
    from pathlib import Path

    from .content.render import HyperframesRenderer, RenderError
    from .content.templates import TEMPLATES

    renderer = HyperframesRenderer(settings.hyperframes_cmd, settings.render_workers)
    failed = 0
    for template in TEMPLATES.values():
        values = {slot.id: slot.default for slot in template.slots.values()}
        with tempfile.TemporaryDirectory(prefix=f"render-test-{template.id}-", ignore_cleanup_errors=True) as work:
            target = Path(out).with_suffix(template.extension).with_stem(f"{Path(out).stem}-{template.id}") if out \
                else Path(work) / f"{template.id}{template.extension}"
            try:
                result = renderer(template, values, target, Path(work) / "work")
            except RenderError as exc:
                print(f"{template.id}: the render broke. {exc}")
                failed += 1
                continue
            for note in result.notes:
                print(f"{template.id}: note: {note}")
            for problem in result.problems:
                print(f"{template.id}: PROBLEM: {problem}")
            failed += bool(result.problems)
            if not result.problems:
                fmt = result.probe.get("format", {})
                length = f"{float(fmt.get('duration', 0)):.1f} s, " if template.format == "reel" else \
                    f"{template.width}x{template.height} JPG, "
                print(f"{template.id}: OK, {length}{int(fmt.get('size', 0)) / 1048576:.1f} MB, sha256 {result.sha256[:12]}")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
