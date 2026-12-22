# Go-live checklist

For Kenneth: everything needed to switch the content engine on, in the order to do it.
Each step can be checked before the next is switched on, and every step can be undone by
unsetting its setting. Nothing is paid, emailed or posted until the step that says so.

## 1. Accounts and keys

| What | Where | Then set |
|---|---|---|
| Anthropic API key | console.anthropic.com, a key for this engine only | `ANTHROPIC_API_KEY` |
| Monthly spend cap | $95: just under the Anthropic key's own $100 monthly limit, so the engine stops itself cleanly first (emails at $76, stops at $95) | `MONTHLY_SPEND_CAP_USD=95` |
| Resend sender | a verified sending domain in Resend | `MAIL_BACKEND=resend`, `RESEND_API_KEY`, `MAIL_FROM` (e.g. `Brin Content <content@brinsolutions.com>`) |
| Who gets what | you, the founder, marketing (comma separated) | `OPS_EMAIL`, `FOUNDER_EMAIL`, `MARKETING_EMAIL` |
| Database | Supabase, the unused project, session pooler address | `DATABASE_URL` |
| Public address | the Railway domain, https | `PUBLIC_BASE_URL` |
| Google service account for the engine (its own, not the poster's) | Google Cloud: a project, the Drive API on, a service account, a JSON key | `GOOGLE_SERVICE_ACCOUNT_JSON` (the whole key file as one value) |
| Its access to the poster's Drive | add the service account's email to the **"Brin social posts" shared drive** as **Content manager** (Manage members). That drive is the poster's workflow and holds nothing else: the seven stage folders sit at its top level, so `DRIVE_ROOT_FOLDER_ID` is the shared drive's own ID (agreed 2026-12-10). The engine builds posts in its own working folder there, moves them into Inbox, follows them through the other stages, and remakes them in Rejected | |
| The poster's root folder | the same value as the poster's own `DRIVE_ROOT_FOLDER_ID` (the folder holding Inbox) | `DRIVE_ROOT_FOLDER_ID` |

Set `SCHEDULE_TIMEZONE=Asia/Manila` so the ideas email arrives at 8 AM Manila (unset, every time is US Central).
The rest have safe defaults: `RUN_DAYS` (Monday to Friday), `RESEARCH_PAIN_POINTS_PER_DAY` (2),
`RESEARCH_RUN_MAX_USD` (3), `RENDER_WORKERS` (2), `RENDERS_DIR`, `HYPERFRAMES_CMD` (the image sets these).

## 2. Switch on, one step at a time

1. **Deploy, jobs off.** Merge the open pull request into main; Railway builds the image (the
   engine and the dashboard, one service, same start command and `/health` as before). Leave
   `RUN_JOBS` unset. Check: the health page answers, the address shows the dashboard's sign-in
   page, and in the Railway shell `python -m engine check-settings` says "Settings OK".
2. **Rendering on the server.** In the Railway shell: `python -m engine render-test`. Every
   template should print OK (the reel takes about a minute). Optional: `python -m engine dry-run`
   walks one post per template through script checks, render and hand-off into a local stand-in
   for the Drive (nothing paid, sent or uploaded).
3. **Jobs and email.** Set `RUN_JOBS=1` and the Resend settings. Next morning you get nothing
   unless something is wrong; `python -m engine status` shows the heartbeat and the month's spend.
   Try `python -m engine pause`, then `resume`.
   Switched on partway through a day, that day's earlier jobs show as "Missed" (they are never run
   late). That is expected on day one, and is why switching on in the evening is the calm option.
   **The dashboard needs real email too:** signing in sends a link to `OPS_EMAIL` or
   `FOUNDER_EMAIL`, so it works once `MAIL_BACKEND=resend` is set (before that, the link only lands
   in a file inside the container). Sign in at the Railway address, and pause and resume from the
   Engine tile as well.
4. **Research.** Set `RESEARCH_OPTIONS=A,B` and `ANTHROPIC_API_KEY`. Run `python -m engine research-now`
   once by hand and read what it found; then let it run for the A/B week and compare with
   `python -m engine research-report --days 7`. Leave `RESEARCH_MODE` unset that week (daily).
   After it: keep the winner (`RESEARCH_OPTIONS=A` or `B`) and set `RESEARCH_MODE=as_needed` and
   `RESEARCH_RUN_MAX_USD=6`. Research then runs only when the stock of unused themes runs low (and at
   least weekly); `python -m engine status` shows each day's choice, and the Friday summary counts
   the days it skipped.
5. **Ideas email.** Set `IDEAS_ENABLED=1`, `MARKETING_EMAIL`, `PUBLIC_BASE_URL`. Marketing gets ideas at
   8 AM Central, a reminder at noon if nothing is picked, and the top idea is chosen at 3 PM.
6. **Posts to the founder.** Set `CONTENT_ENABLED=1` together with the two Google settings. The
   day's pick is scripted, rendered and put in the poster's Inbox within minutes; marketing gets a copy
   by email; the founder approves it in the poster as usual. Without the Google settings, pieces wait
   and are failed after 3 days with an email saying Drive is not set up.
   Optional, any time after: the "Send the review link again" button on posts waiting for the founder.
   Make one random secret of at least 32 characters, set it as `ENGINE_API_TOKEN` in the poster and as
   `POSTER_API_TOKEN` in the engine, plus `POSTER_URL` (the poster's https address) in the engine.

7. **Reels and images by the brag agent.** Set `BRAG_ENABLED=1` (and, if wanted, `BRAG_REEL_MAX_USD`, default 3,
   and `BRAG_IMAGE_MAX_USD`, default 2): every reel and every 4:5 image is then designed by the brag agent and held to
   the same gate. The agent builds within the ceiling less $0.50; what the gate finds is fixed by one cheap Claude
   call (up to two), never by reopening the agent. With 3 reels a
   week (`RUN_DAYS=mon,wed,fri`) expect about $2.30 a reel. The image carries the Agent SDK, the /brag skill
   (agent/skills/brag, licence in its SOURCE.md) and the HyperFrames skills; with `BRAG_ENABLED=1` the deploy log
   says "Settings problem: ... the server lacks ..." if any is missing. Unset to go back to the templates.

8. **Storyboards (optional, later).** Set `STORYBOARDS_ENABLED=1` once marketing has judged the component reels
   (`python -m engine render-test` makes samples of every component). A reel idea no template fits is then made as a
   storyboard instead of being left unmade; it goes to the founder like any other post. Unset to stop.

## 3. What to expect each day

- 8:00 ideas email to marketing; 12:00 reminder (only if nothing is picked); 15:00 the cutoff choice.
- Within minutes of a pick: "Sent to the founder for approval" to marketing; the post waits in
  the social poster for the founder's approval as usual.
- When the founder rejects: marketing is told whether the engine is making a new version (at most
  two), dropping the idea, or leaving it with them.
- Fridays 16:00: the weekly summary to you and the founder.
- Alerts (to you, and the founder where it matters): spend at 80% and at 100% (which pauses the
  engine), "No post made" when a post could not be made, a scheduled job that failed, a post the
  poster refused (an engine bug), a post folder moved out of the poster's folders, and the engine
  unable to tell whether a post reached the poster.

## 4. Stopping

- `python -m engine pause` stops every scheduled job and every post in progress until `resume`.
- Or unset a step's setting (`CONTENT_ENABLED`, `IDEAS_ENABLED`, `RESEARCH_OPTIONS`, `RUN_JOBS`).
- Marketing can withdraw any post by deleting its folder in the Drive before it is approved.

## 5. Still waiting on people

- Marketing: judge reel v4 and the three image samples (`reels/three-things/renders/three-things-v4.mp4`,
  `images/*/renders/*-v1.jpg`) before more templates are built; set a tracked link in the Instagram bio.
- Marketing: judge the seven newer samples (branch more-templates): `reels/{fair-question,call-you-couldnt-take,
  first-thing-callers-hear,held-for-approval}/renders/*-v1.mp4` and `images/{monday-morning,
  questions-nobody-answered,coverage-week}/renders/*-v1.jpg` (renders are not in git: they are on the machine that
  made them, or run `python -m engine dry-run --template <id>` to make them again).
- The founder or Ramoel: confirm the two Zenoti figures in the knowledge base (needed for the
  sourced-stat card); answer the knowledge base's open questions.
- You: confirm the music bed's licence allows commercial posting; demo-line audio and screen
  recordings when there is time.
