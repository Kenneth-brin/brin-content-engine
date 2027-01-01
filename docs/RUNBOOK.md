# Runbook: looking after the content engine

For whoever looks after the engine, today Kenneth. What it does each day, what each email means and what to do, how to
stop it, where every account lives, and how to change keys. The founder has a shorter version in the dashboard
(**Help**). How it is built: [ARCHITECTURE.md](ARCHITECTURE.md). Switching it on the first time: [../GO-LIVE.md](../GO-LIVE.md).

## Where everything lives

No secrets here: keys live only in Railway's variables and the owners' password managers.

| What | Where | Owner |
|---|---|---|
| The service (engine, dashboard, worker) | Railway, its own project; public address `content-researcher-and-creator-production.up.railway.app` | Kenneth |
| Code | GitHub `Kenneth-brin/brin-content-engine`; `main` deploys to Railway automatically | Kenneth |
| Database | Supabase, the project that was Brin Front Desk's old production database (free plan); `DATABASE_URL` is its Session pooler address, port 5432 | Kenneth |
| Claude | Anthropic Console, a key for this engine only, $100 monthly limit with a warning at $80 | Xavier |
| Email | Resend, the poster's account and its verified `brinsolutions.com` domain, a sending-only key for this engine | Xavier |
| Google Drive | The engine's own service account `content-engine@brin-social-poster.iam.gserviceaccount.com`, in the poster's Google Cloud project, a Content manager on the "Brin social posts" shared drive (ID `0AIpuQLM9vEl-Uk9PVA`, which holds only the poster's seven stage folders) | Xavier |
| The social poster | A separate app and repository (`brin-social-poster`); it reads the shared drive and publishes after the founder approves | Kenneth |

Who decides what: Xavier approves the budget and every post (in the poster); marketing picks the day's idea; Ramoel
answers questions about the product facts in `docs/product-knowledge-base.md`.

## A normal day (Manila time, on the run days: Monday, Wednesday and Friday)

| Time | What happens | Who hears |
|---|---|---|
| 6:00 | Research (every day, or only when the stock runs low with `RESEARCH_MODE=as_needed`) | nobody, unless it fails |
| 7:00 | Heartbeat: database, knowledge base and spend checked, free | nobody, unless it fails |
| 8:00 | "N content ideas for ..." with a "Create this" link per idea | marketing |
| any time | Marketing picks (first click wins), or asks for new ideas with "Suggest something" (up to 3 a day) | |
| 12:00 | A reminder, only if nothing is picked yet | marketing |
| 15:00 | Nothing picked: the top idea is chosen, "Today's content idea was chosen automatically" | marketing |
| minutes after the pick | Scripted, rendered, checked, put in the poster's Inbox: "Sent to the founder for approval" | marketing |
| when the founder decides | Posted; or rejected, then "Making a new version", "Not posting" or "Over to you" | marketing |
| Friday 16:00 | The weekly summary | Kenneth and the founder |

A job whose time passed while the engine was off is recorded as missed, never run late.

## Each email, and what to do

Alerts go to Kenneth and the founder (`OPS_EMAIL`, `FOUNDER_EMAIL`); each is sent once, not every 5 minutes.

| Email | What it means | What to do |
|---|---|---|
| **Content engine: the *job* job failed** | A scheduled job broke; it will not run again today on its own | Read its detail on the dashboard (Engine) or with `python -m engine status`. Research can be run again by hand: `python -m engine research-now --again` |
| **Content engine at 80% of its monthly cap** | Spend reached 80% of `MONTHLY_SPEND_CAP_USD` (now $95) | Look at the Spend page. Either accept that it stops at the cap, or raise the cap, and only together with the Anthropic key's own limit ($100) |
| **Content engine paused: the $95 monthly cap is reached** | Every paid step has stopped until the 1st of next month | Nothing, or raise the cap as above; it carries on by itself next month |
| **Content engine: research option A (or B) failed** | One of two research options broke; the other's results were kept | Read the detail; if it repeats, compare with `python -m engine research-report --days 7` |
| **Content engine: no ideas passed the compliance gate** | No ideas email today: every idea broke a product or brand rule | Nothing urgent; marketing can use "Suggest something". If it repeats, check the rules in the knowledge base |
| **Content engine: a suggestion could not be turned into ideas** | Marketing's suggestion produced nothing usable (they are told too) | Nothing; another suggestion usually works |
| **No post made: "..." could not be made** (+ **Technical details** to Kenneth) | The day's post failed after its retries; the day has no post | Read the technical details. A render problem that repeats: set `RENDER_WORKERS=1` (less memory) |
| **No post made: "..." needs a template we do not have yet** | The picked idea's format has no template | Nothing; it is a sign of which template to build next |
| **Content engine: cannot tell whether piece N reached the social poster** | Drive did not answer clearly after a hand-off | Look in the poster's Inbox and Waiting for approval for the folder; the engine keeps asking by itself |
| **Content engine: the poster refused piece N's folder (Needs fixing)** | The poster rejected the engine's folder: an engine bug | Read `needs-fixing.txt` in the folder (link in the email) and report it to the engineer |
| **Content engine: piece N's folder was moved out of the poster's folders** | Someone moved the post folder by hand | Move it back into the right poster folder, or leave it if that was intended |
| **Over to you: "..." was not approved** (to marketing and Kenneth) | After 2 new versions, or unclear feedback, the post is left with marketing | Marketing decides; the engine keeps following it for 30 days |

## Stopping it

- **Pause everything:** the **Pause** button on the dashboard's Engine tile, or `python -m engine pause` in a shell on
  the service (Railway CLI: `railway ssh`). Research, ideas, making, rendering, hand-off and following all stop; alert
  emails still go out; a pick marketing makes while paused is made after **Resume** (or `python -m engine resume`).
- **Pull back one post** before the founder decides: **Withdraw** on its page in the dashboard (Posts). It waits 6
  seconds (Undo stops it); a post already with the poster is put in the bin, which the poster takes as cancelled.
- **Switch a step off:** unset its setting in Railway: `CONTENT_ENABLED` (posts), `IDEAS_ENABLED` (ideas email),
  `RESEARCH_OPTIONS` (research), `RUN_JOBS` (everything scheduled). Railway restarts the service with the change.

## Checking it is healthy

- `https://<address>/health` answers `{"ok":true}`: the settings are valid and the database answers.
- The dashboard's Overview: Engine tile (what is off, what failed recently), Spend, today's ideas, latest posts.
- `python -m engine status` (in `railway ssh`): paused or not, this month's spend, the last 10 runs.
- Railway's Deployments and Logs for the service; its Metrics for memory (a render uses the most).

## Changing a key or a person

Each change in Railway restarts the service; nothing else is needed.

| Change | How |
|---|---|
| Claude key | Anthropic Console: create a new key for the engine, set `ANTHROPIC_API_KEY`, then delete the old key |
| Resend key | Resend: create a new sending-only key for `brinsolutions.com`, set `RESEND_API_KEY`, then delete the old one |
| Google key | Google Cloud, IAM, Service Accounts, `content-engine`, Keys: add a JSON key, paste the whole file into `GOOGLE_SERVICE_ACCOUNT_JSON`, then delete the old key |
| Database password | Supabase: reset the database password (letters and digits only), update the password inside `DATABASE_URL` |
| Who looks after it | Set `OPS_EMAIL` to the new person (alerts, the summary, dashboard sign-in); give them access to the Railway project and GitHub repository. Removing an address from `OPS_EMAIL` or `FOUNDER_EMAIL` ends its dashboard sessions at once |
| Marketing | `MARKETING_EMAIL`, comma separated |
| The poster link secret (the "Send the review link again" button) | Make a new random value of at least 32 characters; set it as `POSTER_API_TOKEN` here and `ENGINE_API_TOKEN` in the poster at the same time. Until both match, the button answers that the poster could not send it |
| Monthly cap | `MONTHLY_SPEND_CAP_USD`, kept under the Anthropic key's own monthly limit |

Every setting, with its default, is listed in [../.env.example](../.env.example).

## Deploying and rolling back

- **Deploy:** merge a pull request into `main` after CI passes; Railway builds and deploys it, and keeps the old one
  running until the new one answers `/health`.
- **Roll back:** Railway, the service, Deployments, an earlier deployment, Redeploy. If the bad change included a
  database migration, fix forward instead (a new pull request): the database stays on the newer layout.

## How a post is made now (30 Dec 2026)

1. **The director** (engine/content/director.py) writes ten concepts, a second reader marks them, and the best five go to
   marketing with their kind (super creative, educational, selling) and video style.
2. **After the pick** it writes seven openings for a reel, a second reader marks them without knowing which is the original, and
   the best one becomes the first scene. Then it writes a storyboard, and the video agent films it in that style (agent/director/styles).
3. **The checks** (engine/content/brag_agent.py, make_gate): the page and caption rules, repeats of recent posts, the brand
   review, then four that look at the film: would it stop an owner, does it freeze, does anything bump into anything, would
   they stay. Those four lead to cheap fixes but never throw a finished reel away; anything untrue or misleading does.
   For bumping, code measures the real shapes ten times a second. Covered words count as a fault at once; other things that
   touch are shown to a reviewer, who says whether it is an accident or meant. Images and carousels get the same check.
4. **What it costs:** about $3 to $3.50 a post in all. The dashboard's Spend page shows it by step.

**The narrator** (a spoken voice, free, made on our own server) is off until `BRAG_VOICE_ENABLED=1` is set in Railway. It
needs roughly 1 GB of memory while it speaks, so try it on one post first. If it cannot speak, the reel is made without it.

**The music:** agent/music/library.json lists every track with its moods. The director names a mood, and code takes a track of
that mood the last four posts did not use, then writes its credit into the captions. To add a track, on a PC with ffmpeg:
`python agent/music/add.py "Evening" calm` for a title from incompetech.com, or give it a file with --title, --artist and
--source. Use only music licensed CC BY 4.0, listen to it first, then commit the new file and library.json. To drop a track,
delete its entry.

**How loud a reel is:** after the render, code raises the sound to about -14 LUFS, the usual level on social platforms, and
leaves the picture alone. The piece's notes say from what to what. If that step fails, the reel goes out at its old level.

To change the taste, edit words, not code: agent/director/DIRECTOR.md (ideas), STORYBOARD.md (plans), NARRATION.md (the
narrator), styles/*.md (looks),
agent/skills/brin-reel-style/SKILL.md (what is always Brin).

## Known situations

- **"Your credit balance is too low"** in a failed post: the Anthropic account has run out. Top up the organisation the key
  belongs to (Console, Plans & Billing), then press nothing: the next idea is made as usual. A post that failed meanwhile
  is not retried by itself.
- **A reel "rendered at 30 frames a second"** in the notes: 60 was too slow on this server. The reel is fine.
- **"[kept]" in a post's notes:** the reviewers still had a remark after the fixes, a matter of taste. Watch it before approving.

- **The service restarts during a render:** memory. Set `RENDER_WORKERS=1`.
- **`/health` says the database is unreachable:** Supabase pauses a free project after a week without activity (a
  holiday shutdown). Restore it in Supabase; weekday runs keep it awake otherwise.
- **Nobody can sign in to the dashboard:** sign-in needs email (`MAIL_BACKEND=resend`); check Resend's status and the
  key. Open sessions keep working meanwhile.
- **Posts stay "With the founder" after approval:** while the poster has no social platform live, approved posts stay
  in its Approved folder; it clears once a platform is live.
- **Research quality looks weak:** `python -m engine research-report --days 7`, and the themes behind each idea are in
  the dashboard on the post's page ("Script and research").
- **Costs:** Claude is capped at $95 a month by the engine (key limit $100); Railway bills by usage; Supabase, Drive
  and Resend's free tier (3,000 emails a month) cost nothing at this volume.
