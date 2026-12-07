Read this first, then docs/PLAN.md (decisions, budget, roadmap). Then carry on from "Current state".

## Who and what

Kenneth, an engineer at Brin Solutions, builds this with Claude. The engine
markets Brin Front Desk: every weekday it researches med spa pain points,
emails marketing 3 to 5 ideas, and turns the picked one into a reel or image
that goes to the founder for approval in brin-social-poster.

Sibling repos in C:\Users\Kenneth\Documents\brin:
- brin-social-poster: the engine hands finished posts to it by creating a folder
  in its Google Drive Inbox (PLAN.md, Topic 6). Read it, do not change it
  without Kenneth.
- brinfd (Brin Front Desk): Kenneth allowed reading and copying from it (brand
  files). Never touch caller data.

## Rules the code must keep

- Nothing is published without the founder's approval in the poster. The engine
  never posts to a platform itself.
- A laptop or a test never sends real email, uploads to Drive or makes a paid
  call: jobs run only with RUN_JOBS=1, real email only with MAIL_BACKEND=resend.
- Every paid call is recorded in usage_entries with its cost, and every paid
  step calls costs.ensure_budget() first. No cap set means no paid work.
- Every idea, script and caption passes the compliance gate (engine/compliance.py
  first, then the LLM review) before it is emailed or rendered.
- Keys live only in environment variables (Railway). Never in code, files, logs
  or chat. .env is git ignored; .env.example has names only.
- Times and dates are US Central (engine/config.py: CENTRAL).

## How Kenneth likes to work

- One phase at a time: build, verify, report what changed and how it was
  verified, then wait for his go.
- No em dashes anywhere (code, comments, copy, emails, reports). Write the
  character as an escape in code that must match it.
- Plain words in anything the founder or marketing will read.
- Verify with the tests, and check the important tests fail when the code is
  broken on purpose, then restore.
- Commit locally only when he says so. Ask before anything outward-facing
  (pushing, deploying, sending real email, posting).
- On Windows, write patch scripts to files rather than shell heredocs.
- Account setup is his: write code against setting names, never ask for keys.

## Running it

    py -3.11 -m venv .venv
    .venv/Scripts/python.exe -m pip install -r requirements-dev.txt
    .venv/Scripts/python.exe -m pytest                 # SQLite
    TEST_DATABASE_URL=postgresql+psycopg://... pytest  # Postgres
    .venv/Scripts/python.exe -m ruff check engine tests migrations
    .venv/Scripts/alembic.exe upgrade head             # uses DATABASE_URL
    .venv/Scripts/python.exe -m engine status          # pause, spend, recent runs
    .venv/Scripts/python.exe -m engine check-kb

Production (Railway) runs start.sh: migrations, then the FastAPI web process,
and the Procrastinate worker when RUN_JOBS=1. The worker ticks every 5 minutes;
engine/schedule.py runs each slot once per Central day and skips missed ones.

When upgrading Procrastinate, apply its migrations from
`procrastinate.schema.SchemaManager.get_migrations_path()` in a new Alembic
migration (the first migration installs its schema at the pinned version).

## Current state

- Phase 0 (foundation) built and verified on 2026-12-07, waiting for Kenneth's
  go before Phase 1. Not committed yet.
- Built: settings and safety switches, Supabase-ready models and migrations
  (with Procrastinate's queue), knowledge base loader, automatic compliance
  checks, cost log and spend cap (80% warning, stop at 100%), one-email-per-
  incident alerts, Resend/file mailer, scheduler with a free daily heartbeat
  job, health check, pause switch, Dockerfile, start.sh, railway.json, CI.
- Not deployed. Kenneth's setup list is in PLAN.md, Topic 8.
- Reviewed 2026-12-07 by an independent review pass: 14 issues found (13 by the
  reviewer, 1 more by Claude) and fixed, each with a test that fails when the bug
  is put back. Highlights: alerts are stored before sending and retried each tick;
  interrupted runs are failed and alerted; the tick uses the real time; the
  compliance checks cover hashtag, camel-case and plural forms and allow
  negated brand-voice lines.
- Next: Phase 1, the researcher (options A and B side by side for a week).

## Known gaps for Phase 1

- ensure_budget() checks before a call, so the one call that crosses the cap
  (or two at once) can overshoot it by that call's cost. Phase 1 adds per-run
  limits (searches, rewrites, tokens per call) from PLAN.md Topic 7 so one call
  stays small.
- The compliance negation waiver can let a rare phrasing through ("Not only
  answered but booked"). The LLM review in Phase 2 is the second layer.
- Run compliance checks only on publishable text (hooks, scripts, captions,
  on-screen text), never on research quotes, which may legitimately say "booked".
