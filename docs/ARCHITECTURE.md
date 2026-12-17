# How the content engine is built

For the next engineer. What runs where, how a post travels, and where each part lives in the code. For running it day
to day see [RUNBOOK.md](RUNBOOK.md); for why things are this way see [PLAN.md](PLAN.md); for the build history and
the rules the code keeps see [../HANDOFF.md](../HANDOFF.md).

## One service, three processes

Everything runs in one Railway service, from one Docker image (`Dockerfile`), started by `start.sh`:

| Process | Listens on | Job |
|---|---|---|
| **Next.js** (`web/`) | Railway's public port | The dashboard, the sign-in pages, and the public addresses (`/health`, marketing's `/pick` and `/suggest` links), passed through to the engine |
| **The engine's web app** (FastAPI, `engine/web.py`) | `127.0.0.1:8000` only | The private dashboard API, the pick and suggest pages, the health check |
| **The worker** (Procrastinate, `engine/worker.py`) | nothing | Runs the tick every 5 minutes, only when `RUN_JOBS=1` |

`start.sh` runs the settings check and the database migrations first, then makes a fresh `INTERNAL_API_TOKEN` at every
boot, known only to Next.js and the engine: the engine's API answers nothing without it, and has no public address at
all. If any process stops, the whole service stops and Railway restarts it.

Outside services: **Postgres** on Supabase (the engine's data and its job queue), **Claude** (Opus 5.5 for planning,
judging, ideas, checks and scripts; Haiku 5.5 or Opus for research gathering, with web search and fetch), **Resend**
(email), **Google Drive** (the "Brin social posts" shared drive the social poster reads), and, inside the image,
**HyperFrames** with Chrome and FFmpeg for rendering.

## How a post travels

```mermaid
flowchart LR
    R["Research<br/>6:00 Central"] --> T[("Themes with<br/>evidence")]
    T --> I["Ideas email<br/>8:00"]
    I --> M{"Marketing picks<br/>(or the top idea at 3 PM)"}
    M --> S["Script<br/>+ compliance checks"]
    S --> V["Render<br/>+ automatic QA"]
    V --> D["Folder into the<br/>poster's Inbox (Drive)"]
    D --> P["Social poster:<br/>founder approves"]
    P -->|posted| Done([Posted])
    P -->|rejected with feedback| F["Engine reads feedback:<br/>new version, drop, or<br/>leave with marketing"]
    F -->|new version| S
```

1. **Research** (`engine/research/`): plans searches over the day's pain points plus industry news and competitors,
   gathers posts and pages with Claude's web tools, then judges them into scored themes, each with its evidence. With
   `RESEARCH_MODE=as_needed` it first counts the stock of unused themes and may skip (`research/stock.py`).
2. **Ideas** (`engine/ideas/`): turns themes into 5 ideas, each tied to its evidence; every idea passes a compliance gate
   (code checks, then a Claude review) before marketing sees it. The email has a "Create this" link per idea and a
   "Suggest something" link. A reminder goes at noon if nothing is picked; at 3 PM the top idea is chosen.
3. **Making the post** (`engine/content/`): the pick becomes a script for one of the templates in `reels/` and `images/`,
   checked again (`lines.py` holds the product's exact lines; `captions.py` the per-platform captions), then rendered
   and checked automatically (length, size, frames).
4. **Hand-off** (`content/handoff.py`): the engine builds the post folder (media plus `post.txt`) in its own working
   folder on the shared drive, then moves it into the poster's Inbox. It never publishes anything itself.
5. **Following it** (`content/tracking.py`): every tick, the engine looks at which poster folder each post is in
   (Waiting for approval, Approved, Posted, Rejected, Needs fixing, Failed). On a rejection it reads the founder's
   `feedback.txt` and makes a new version (at most 2), drops the idea, or leaves it with marketing.

## The tick

The worker's tick (`engine/tick.py`, every 5 minutes) does, in order: the scheduled jobs that are due
(`engine/jobs.py` and `engine/schedule.py`, each once per US Central run day: research 06:00, heartbeat 07:00, ideas
08:00, reminder 12:00, cutoff 15:00, the weekly summary Fridays 16:00; a slot whose window passed is recorded as missed,
never run late), then marketing's suggestions, following posts at the poster, scripting the day's pick, rendering,
and the hand-off. One part failing never stops the others or the next tick. The pause switch (`engine/state.py`) stops
all of it; alert emails still go out.

## Money

Every Claude call is priced from its token counts and logged (`engine/costs.py`, `engine/prices.py`) before the next
one is allowed. At 80% of `MONTHLY_SPEND_CAP_USD` an email goes out; at 100% every paid step stops until the next
month. Research has its own per-day ceiling (`RESEARCH_RUN_MAX_USD`).

## The dashboard

`web/` is a Next.js app. `src/proxy.ts` sends anyone without a session cookie to sign in before anything is drawn;
the `(dash)` layout asks the engine (`/api/dash/me`) before drawing the frame; the engine checks the session again on
every data call (`engine/dashboard/`). Sign-in is by an emailed one-time link, only for `OPS_EMAIL` and
`FOUNDER_EMAIL`; sessions last 14 days in an HttpOnly cookie. Pages: Overview, Posts (with Withdraw, before the
founder decides), Weekly, Insights, Spend, Help. A post waiting for the founder can have its review link emailed to
him again: the engine asks the poster (`engine/dashboard/review_again.py`, POSTER_URL), which sends the
link to the founder only and answers with a status, so the engine still cannot approve or publish.

## Code map

| Where | What |
|---|---|
| `engine/config.py` | Every setting, its default and its checks (`python -m engine check-settings`) |
| `engine/models.py`, `migrations/` | The database tables and their migrations (Alembic, applied at every start) |
| `engine/research/` | Research: `run.py` the run, `gather.py` web gathering, `prompts.py`, `rotation.py` which pain points, `scoring.py` theme scores, `stock.py` research as needed, `report.py` the A/B report |
| `engine/ideas/` | Ideas: `generate.py`, `gate.py` the compliance gate, `flow.py` the day (email, reminder, cutoff, suggestions), `emails.py`, `links.py` the pick links, `trail.py` the evidence trail |
| `engine/content/` | Posts: `flow.py` scripting and rendering, `script.py`, `templates.py`, `lines.py`, `captions.py`, `render.py`, `handoff.py`, `tracking.py` |
| `engine/dashboard/` | The dashboard's API, sign-in (`auth.py`), the data behind each page (`views.py`), Withdraw |
| `engine/schedule.py`, `jobs.py`, `tick.py`, `worker.py` | When things run |
| `engine/costs.py`, `notices.py`, `mailer.py`, `summary.py` | Spend, alert emails (each sent once), email sending, the Friday summary |
| `engine/knowledge.py`, `docs/product-knowledge-base.md` | The product facts and rules every prompt and check uses |
| `reels/`, `images/` | The HyperFrames templates (one folder each) |
| `web/src/` | The dashboard: `app/` pages, `components/dashboard/`, `lib/engine.ts` (the only way it reaches the engine), `proxy.ts` |
| `tests/`, `e2e/` | Engine tests (pytest; Claude, Drive and email are stand-ins) and browser journeys (Playwright) |
| `.github/workflows/ci.yml` | CI: lint, tests on SQLite and Postgres, the web build, the browser journeys, and the full image |

## Testing

`pytest` runs the engine's tests on SQLite; with `TEST_DATABASE_URL` set, on Postgres (CI does both). Nothing paid is
ever called: Claude, Drive and email are scripted stand-ins (`tests/fake_claude.py`, `tests/conftest.py`). The
browser journeys in `e2e/` click through the real dashboard build with a fresh engine behind each test. CI's image job
builds the real container, renders every template inside it, and checks that only the dashboard is reachable.
