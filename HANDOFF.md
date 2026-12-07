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

- Phase 0 (foundation) committed (d3e4c23).
- Phase 1 (researcher) built and verified on 2026-12-07, not committed yet,
  waiting for Kenneth's go. Research is OFF until RESEARCH_OPTIONS is set.
  - Flow: rotation picks 2 pain points (plus industry news and competitors every
    day); Opus plans up to 12 searches; per option, the gatherer (A: Haiku,
    B: Opus) searches with web_search/web_fetch and reports through the strict
    record_evidence tool; Opus judges and groups evidence into scored themes.
  - Evidence checks in code: URL must come from its own search results; dates
    readable and within 30 days, cross-checked with the search result's date;
    quotes checked word for word against fetched pages (quote_verified);
    usernames scrubbed from every field.
  - Money: monthly cap on every call; RESEARCH_RUN_MAX_USD per option per day
    (gathering stops at 70% of it, the judge only runs under it); 8 searches
    per gather conversation; research once a day (research-now --again for more).
  - Independent review: 12 findings plus smaller items, all fixed, each with a
    test that fails on the reviewed code.
- Commands: python -m engine research-now [--again], research-report --days 7,
  check-settings (start.sh runs it first).
- Next: Kenneth sets ANTHROPIC_API_KEY, MONTHLY_SPEND_CAP_USD and
  RESEARCH_OPTIONS=A,B; run research-now once by hand and read the evidence;
  then the test week, then choose A or B. Phase 2 (ideas and email) after.

## Known gaps

- The call that crosses a ceiling or the monthly cap can overshoot it by that
  one call's cost (checks happen before each call).
- A request that times out on our side but completes at Anthropic is billed
  and not recorded (the SDK retries up to 3 times). Rare; watch the Console
  bill against the cost log in the first weeks.
- Haiku's price tier is picked from the request's input tokens, which may add
  up several server-side search steps; option A's logged cost may be slightly
  high. Compare against the Console during the test week.
- Quotes can only be verified when the page was fetched; search-only evidence
  has quote_verified false. Phase 2 should prefer verified quotes.
- Server-side refusal fallbacks are off: a declined attempt is not in the
  top-level usage, so the cost log would undercount. A refusal skips the stream.
- The compliance negation waiver can let a rare phrasing through ("Not only
  answered but booked"). The LLM review in Phase 2 is the second layer.
- Run compliance checks only on publishable text, never on research quotes.
