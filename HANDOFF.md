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
- Phase 1 (researcher) built and verified on 2026-12-07, pushed to the
  phase-1-researcher branch (not merged into main). Research is OFF until
  RESEARCH_OPTIONS is set.
  - Flow: rotation picks 2 pain points (plus industry news and competitors every
    day); Opus plans up to 12 searches; per option, the gatherer (A: Haiku,
    B: Opus) searches with web_search/web_fetch and reports through the strict
    record_evidence tool; Opus judges and groups evidence into scored themes.
  - Evidence checks in code: URL must come from its own search results; dates
    readable and within 30 days, cross-checked with the search result's date;
    quotes checked word for word against fetched pages, every fragment
    (quote_verified; PDFs are fetched but cannot be checked, so unverified);
    usernames scrubbed from every text field; Reddit profile pages refused.
  - Money: monthly cap on every call; RESEARCH_RUN_MAX_USD per option per day,
    worked out from the cost log (each call is tagged with its research run,
    so a crash cannot reset it); gathering stops at 70% of it and the judge,
    retry included, only runs under it; 8 searches per gather conversation;
    research once a day (research-now --again for more); a second run of an
    option that is still going is refused, and one left running for 3 hours
    is closed as interrupted.
  - Rotation counts a stream only when it was really searched.
  - Independent reviews: review 2 (Phase 1) 12 findings, review 3 (whole code,
    fresh clone of the pushed branch) 9 findings. All fixed, each with a test
    that fails on the code as reviewed.
- Phase 2 (ideas and the daily email) built on branch phase-2-ideas (on top of
  phase-1-researcher, which is PR #1 with CI green). Off until IDEAS_ENABLED=1.
  - 08:00 ideas from today's themes (both options during the A/B week), strongest
    first; each idea cites evidence by id and its trail is built from the database,
    so it can only cite what research found. Thin days: banked ideas whose evidence
    is still recent (each reused once, re-checked), then evergreen content angles.
  - Compliance gate: automatic checks, then Opus review of what passed; an idea
    gets up to 3 checks (2 rewrites), then is dropped. No verdict is not a pass.
  - One email per marketing person with personal links (only token digests are
    stored; links expire at 3 PM). Opening a link only shows a page; the page's
    button picks. First pick wins (day_picks has one row per day).
  - Suggestions: up to 3 a day, processed on worker ticks, fenced in the prompt
    as a request; none after the pick or the cutoff. 12:00 reminder if nothing is
    picked; 15:00 the latest set's top idea is chosen. Unpicked ideas are banked.
  - A pick goes on to Phase 3 (below) when CONTENT_ENABLED=1.
  - Independent review 4 (Phase 2): 5 bugs and 6 smaller issues, all fixed with tests
    that fail on b2080bf. Banked ideas are offered once (originals only) and before
    evergreen, through the whole gate; evidence age is worked out on the day shown;
    batches own a daily slot (0 morning, 1 to 3 suggestions, unique) and a
    suggestion is claimed before it is paid for, so nothing is emailed twice; ideas
    are re-checked against the pick and 3 PM just before emailing; stuck or failed
    suggestions are reported to the person who asked; emails that reach nobody fail
    the job; a missed cutoff is settled the next morning; the web access log is off
    (it recorded pick links); forms over 8,000 bytes are refused unread.
- Phase 3 (reels and images) in progress on branch phase-3-content (on top of
  phase-2-ideas, PR #2). Off until CONTENT_ENABLED=1 (needs IDEAS_ENABLED=1).
  - Reel template 1, "Three things it will not do" (storyline A, the 9:12 PM caller),
    in reels/three-things: HyperFrames, 1080x1920, 24.5 s, every word a variable with a
    length limit. v3 (2026-12-08) is the one for marketing to judge: every answer is a
    fixed reply the demo line speaks word for word when the caller's words trip that
    refusal gate (the med spa clinical refusal; the ruled-out topic refusal for a
    discount; the demo tenant's own emergency script for skin gone white after filler).
    v1 and v2 showed lines the demo does not say in those situations. Waiting for
    marketing to judge it as the quality bar before more templates are built.
  - Structured script (engine/content): each worker tick, today's pick is claimed (a
    piece row, unique per idea, status waiting), even while paused or at the spend cap,
    so midnight cannot lose it; unless paused, each waiting piece is moved to scripting
    in one conditional update before any paid call. Opus fills the template's slots and
    writes the three captions. The product's answers are never written by Claude: it
    picks one of 3 lines by id (engine/content/lines.py), and each caller question must
    contain one of that line's trigger phrases and none of an earlier gate's. Lines and
    triggers are checked against brinfd's source by tests when brinfd is checked out
    next to this repo (skipped in CI). Code also checks slot limits (read from the
    composition), the compliance rules on every word shown and every caption, every
    on-screen text repeated in each caption, captions quoting only on-screen text, the
    poster's caption limits and post.txt setting lines (split as the poster splits),
    exactly one tracked link and no other address on Facebook and LinkedIn, "link in
    bio" and no link on Instagram. Then the Opus review (a pass that lists a problem is
    not a pass); up to 3 rounds. Passing Anthropic outages are retried on later ticks
    (3 tries); each paid call refreshes a heartbeat, and a piece is failed as stuck only
    60 minutes after its last call. Failed, does not fit, image (no image template
    yet), stuck, or still waiting 3 days after its pick: Kenneth, the founder and
    marketing are told. `python -m engine tick` runs the same tick as the worker.
  - Independent review 5 (the script step): 3 bugs and 7 smaller issues, all fixed
    with tests that fail on the reviewed code; 47 of 48 sabotage checks caught (the
    48th changes nothing, as only today's picks are claimed).
  - Next steps: render the scripted piece on the worker (Dockerfile needs Node,
    Chromium and ffmpeg), automatic QA, hand-off to the poster's Drive Inbox, status
    tracking, reject and regenerate, image templates, weekly summary.
- Commands: python -m engine research-now [--again], research-report --days 7,
  check-settings (start.sh runs it first).
- Next: Kenneth sets ANTHROPIC_API_KEY, MONTHLY_SPEND_CAP_USD and
  RESEARCH_OPTIONS=A,B; run research-now once by hand and read the evidence;
  then the test week, then choose A or B. Phase 2 (ideas and email) after.

## Known gaps

- The music bed in reels/three-things (assets/bgm/track.mp3) is from the HeyGen
  catalog; confirm its licence allows commercial posting before the first post.
- The Instagram bio link must carry its own UTM tag (utm_source=instagram); that is
  set by marketing in the Instagram profile, not by the engine.
- The reel's question check uses trigger phrases from the product's vocabulary, not
  the product's full matcher (which stems words and has exceptions): it is strict on
  purpose, and the LLM review is the second layer. If brinfd changes a gate's words
  or the demo's emergency script, the product tests fail locally (not in CI).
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
- Two runs of the same option started within milliseconds of each other could
  both pass the in-progress check (no database lock). The scheduler runs one
  job at a time, so this needs a manual run fired at the very same moment.
- Evidence links to posts on X, Instagram or Facebook carry the poster's handle
  in the URL itself. They are kept (a source link is needed); Reddit profile
  pages are refused. Decide in Phase 2 whether marketing sees such links.
- The customer-subject waiver in the compliance checks lets "you confirm" and
  "staff can book" through; a sentence with an unusual subject may still be
  refused or waived wrongly. The LLM review in Phase 2 is the second layer.
