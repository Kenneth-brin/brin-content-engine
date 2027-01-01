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

## Brag agent in the daily flow (2026-12-17, merged: PRs #24 to #27)
- BRAG_ENABLED=1: every reel is made by the brag agent (engine/content/brag_agent.py make_reel), images keep
  templates. Piece.template is "brag"; Piece.script holds the reel folder (RENDERS_DIR/brag/piece-<id>-r<rev>/reel),
  which the render step renders as is. The agent's own cost goes in the ledger (step content.brag); no reel starts
  with less than BRAG_REEL_MAX_USD (default $3) left of the cap. A running meter interrupts the session at the
  ceiling; fix rounds stay in the open session (cached). A rejected brag reel is remade with the founder's
  feedback in BRIEF.md. tests/test_brag_flow.py covers it with a stand-in session.
- The image (17 Dec): the /brag skill is in the repo (agent/skills/brag, SOURCE.md: MIT skill, CC BY 4.0 music
  credited on every post, Kenney sounds; licence checked by Kenneth); the Dockerfile copies agent/ and copies the
  hyperframes, hyperframes-cli and media-use skills out of the pinned npm package (Apache-2.0; `skills update` needs
  git and is unpinned); hyperframes-registry is optional. Requirements pin claude-agent-sdk 0.2.198. The agent's
  shell guard also refuses absolute Linux paths outside its folder (/proc/self/environ holds the API key). check-settings refuses BRAG_ENABLED=1
  when a piece is missing (brag_agent.missing_pieces), and CI's image job runs that check inside the image.
- Stills that mean something (17 Dec, after Kenneth's first prod image: "what the hell does it mean?"): the
  skill's Stills section now starts from a one-sentence message (NOTES.md `Message:`), a headline that says it, a
  picture that needs no key (no charts, grids or legends), and makes the call to action optional (captions carry the
  link). The gate adds a glance test for stills (brag_agent.glance, step content.brag-glance): one snapshot goes to
  Opus as an owner's two-second look; unclear or off-message fails into the cheap fix rounds. GitHub skills checked
  and why none was imported: agent/skills/brin-reel-style/SOURCE.md (the caption tells list is adapted from Corey
  Haines' MIT marketing skills).
- Variety (29 Dec, marketing's feedback: the brand is fine, but people may not watch or may leave; more kinds of post,
  half of them super creative, with viral hooks, stories, transitions, trends, narration, carousels). Two live reels
  four days apart were nearly the same film. Step 1, branch content-variety (engine/content/variety.py): each idea has a
  kind (creative, educational, selling; ideas.kind, migration 0009) and the ideas step is told which kinds are due so
  four weeks move to 50/25/25; with BRAG_ENABLED ideas are no longer cut to the old templates; the ideas step and the
  agent are shown the last 6 posts (what each showed is kept in Piece.script "shown"); code refuses a repeated line, a
  second clock-time opening, and a product sentence used in the last 3 posts (also in the agent's own lock check,
  recent.json); reels start from an empty page (blank.html), not the kit; the style skill fixes only the brand; a stop
  test (step content.brag-stop) judges the frames at 0, 1 and 2 s. Motion (Kenneth: "remotion clear anims", with marketing
  first): his four Remotion films (brinfd/Videos) are still for 15 to 22% of their length, never over 2.5 s; ours were
  34 to 72%. The same moves are in blank.html (words, wordsOut, alive, camera, openInto, pulse), reels run at 60 fps, and
  the gate drafts the film, measures stillness (still_problems) and has it watched whole (step content.brag-watch, about
  5 cents: where an owner leaves; does it mislead, for example a call drawn as texting). stop, still and watch are matters
  of judgement: they drive the cheap fixes but never fail a reel alone ([kept] in gate_notes); misleads does. Remotion
  itself was not adopted: a company licence over 3 people, $100 a month minimum for automated rendering. Next: step 2 stock footage and narration (Kokoro,
  local), step 3 carousels (the engine and the poster, which takes one file a post). Higgsfield: only if marketing still
  wants filmed people after this; not priced yet.
- The director (30 Dec, engine/content/director.py, library in agent/director/, credits in its SOURCES.md): the agent was a
  builder with no director. With BRAG_ENABLED the ideas step is now director.concepts: ten concepts from a truth, each with
  a kind, one of ten video styles and one of ten story shapes; a second call that never sees the writer's reasons marks
  them; under 18 of 30 or a failed must (clear, ours, doable, honest) sends the writer back once; code picks a varied
  set. After the pick, director.storyboard plans the film (checked by board_problems, one retry, None falls back to the
  builder planning for itself); the builder gets STORYBOARD.md and STYLE.md; the watch test holds the film to its hero
  moment. ideas.style and ideas.shape are in migration 0009. Measured: concepts $0.30 to $0.45 a set, a storyboard about $0.28.
  First directed reel, "Okay, Hypothetically" (big words): $2.12, passed every check on the first try. A 60 fps render that
  is too slow for the server falls back to 30 (render.py).
- Trials 17 Dec: rounds 1 to 4 cost $4.40, $3.42, $3.72, $2.33 (the last with the meter). Style changes from
  Kenneth: five looks (not only navy to cream), centred on x 540 (checks use the Reels safe zone, not TikTok's),
  big subject and no filler, no names for callers or clients, captions "this is us, how it helps you", no black
  flash (filters keep blur and brightness: a code lock).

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
- Times and dates follow SCHEDULE_TIMEZONE (engine/config.py: zone()); production is Asia/Manila.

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
    .venv/Scripts/python.exe -m ruff check engine tests migrations e2e
    .venv/Scripts/python.exe -m pytest e2e --browser-channel msedge   # browser journeys (needs a web/ build)
    .venv/Scripts/alembic.exe upgrade head             # uses DATABASE_URL
    .venv/Scripts/python.exe -m engine status          # pause, spend, recent runs
    .venv/Scripts/python.exe -m engine check-kb

Production (Railway) runs start.sh: migrations, then the FastAPI web process,
and the Procrastinate worker when RUN_JOBS=1. The worker ticks every 5 minutes;
engine/schedule.py runs each slot once per day in that zone and skips missed ones.

When upgrading Procrastinate, apply its migrations from
`procrastinate.schema.SchemaManager.get_migrations_path()` in a new Alembic
migration (the first migration installs its schema at the pinned version).

## Current state

**Status 2026-12-31: live since 23 Dec, PAUSED by Kenneth on 30 Dec for the holidays. PRs #29, #30 and #31 are on main
(550b986); nothing is mid-build.** Resume from the dashboard before 6 AM Manila on Monday 4 January 2027 (Sunday evening is
easiest). Missed slots are skipped; a pick that was waiting is made after Resume. The poster is separate and still publishes
what the founder approves while the engine is paused.

What #30 and #31 added:
- Collision check (rebuilt on branch clash-checker, see below), scenes that follow with But or So, and the cold listen (director.cold_listen: the spoken
  lines alone must say what is wanted, what stops it and what changes).
- Narrator (engine/content/narration.py, Kokoro, free): off until BRAG_VOICE_ENABLED=1. Heart for regular reels, George for
  documentaries. Not tried on Railway yet; it needs roughly 1 GB while it speaks (an estimate).
- The fixer (brag_agent.fix_page, used by live reels and images): it sees pictures of the places the problems name, each
  labelled with its true slide or second, and is told what earlier rounds did. The best version is kept, a round that is no
  better is undone, and edits that remove the brand files are refused. About 11 cents a fix (was about 22). Tried for real on
  the sample carousel only, not on a reel, so watch the first live one.
- Carousels, engine side only (engine/content/carousel.py, agent/director/CAROUSEL.md, carousel.html in brin-reel-style):
  5 to 8 slides, 1080x1350 JPG. The daily flow cannot choose one yet and there is no setting for it; only
  `agent/trial.py --carousel` makes them. The caption repeats the cover's words only; each slide's words become its alt text
  (this bends the PLAN.md rule on text in images; Kenneth can ask for strict). The sample, "Six answers your phone should never
  have to make up", cost $3.00 and needed hand fixes.

The clash checker (31 Dec, branch clash-checker; Kenneth: "clashing components that what i dont want to happen"):
- The old one compared words only, looked at objects on a few frames, and called a page clean when it could not look. Now
  engine/content/clash.js is put into a copy of the page and measures real shapes every 0.1 s in the browser that
  `hyperframes check` opens, whatever the page's data-layout-* excuses say. It answers through the console.
- engine/content/clash.py judges. Certain, nobody is asked: words covered, or two lines of words on each other. Things that
  touch: a frame of that moment with a red box goes to Opus (step content.brag-clash, 0 to 8 cents a post, nothing when
  nothing touches), which says accident or meant. At most ten pictures. "Could not be measured" is a problem, never clean.
- What was judged to be meant is remembered for the other rounds of that post and not asked again until it moves: on a real
  trial the reviewer changed its mind about spots nobody had touched, and good fixes were undone for it.
- Two extra fix rounds (CLASH_ROUNDS) only when things still bump and the rest is soft. After them the post still goes to
  the founder, as before.
- Tests: tests/test_clash.py, and e2e/test_clash_script.py in a real browser (locally: --browser-channel msedge).

The opening (31 Dec, branch openings; marketing's worry is that nobody watches): engine/content/openings.py runs between the
pick and the storyboard, for reels only. It writes the idea's own opening and six other ways in, code drops what may not be
shown, and a judge who is not told which is which marks them twice, in opposite orders. The storyboard's first scene is the
best one. If anything fails, the storyboard finds its own opening as before. About 18 cents a reel; the choice is in the
piece's notes ([opening]). On four saved ideas a new opening beat the idea's own three times. No reel has been filmed with it
yet. Showing the end first was tried and dropped: it came last or near last each time.

Music and narration (1 Jan 2027, merged as #34; marketing: narration "would be so game changer", different bgm
"a vital part"): engine/content/music.py and agent/music/. Seven moods. The storyboard names one, code picks a track that rested
for four reels (a near mood before a repeat), the builder gets only that track and MUSIC.md. After the build, code adds the
music if it was left out and lowers it to 0.14 under a narrator; read_captions writes the credit of whatever track the page
plays. The piece's script JSON keeps "music" and "narrated", so the director sees what the last reels sounded like. With
BRAG_VOICE_ENABLED=1 the ideas step may write narrated ideas too, about half of the reels.

Loudness (1 Jan 2027, branch louder-reels): finished reels measured about -22 LUFS because the mix leaves room for a voice.
render.py (_louder) measures the rendered video and raises it to -14, peaks pressed down 7 dB at most, video stream copied.
It never fails a post; the piece's notes say what it did. Needs only ffmpeg, no AI cost.

Next, in order:
1. Watch the first reel or image after the resume. It may be the first the server makes with the director and the new fixer.
2. Marketing judges the sample carousel (would he swipe to the end, would he post it?) and the sample reels.
3. Only if he likes it and Kenneth says go: the poster learns to take several images (postfile.py check_folder refuses more
   than one media file today; approval page, locking, Instagram and Facebook publishers follow). It must be live before the
   engine is connected to carousels, or the engine sends folders the poster refuses.
4. Average watch time of each reel, noted from Instagram, starting with the ones from before the director. Marketing's worry
   is that people do not watch or leave early, and nothing here measures that yet.
Later: the narrator on Railway, a small library of approved faceless photos, removing the older reel makers after a week or
two of good live runs.

Local tests: 4 of 732 fail, all test_every_fixed_sentence_is_the_products_own_words, because the Front Desk redesign on
Kenneth's PC changed product phrases (CI skips them). Update the engine's lines when that redesign ships. New tests must not
need the HyperFrames skills installed at home: CI lacks them (tests/test_carousel.py stand_in_skills).
Nor ffmpeg or node: CI's test machine has none of them. Before a PR, run the suite with an empty HOME and without them on
PATH.

**Before go-live (2026-12-18):**
Set in Railway on 17 Dec: RESEARCH_OPTIONS=A (won the A/B: 12 vs 6 evidence kept, $0.51 vs $1.00 over 2 days),
RESEARCH_MODE=as_needed, RESEARCH_RUN_MAX_USD=6, RUN_DAYS=mon,wed,fri, real founder and marketing emails;
check-settings OK (run it as app: `runuser -u app -- env HOME=/home/app python -m engine check-settings`; as root
it falsely reports missing HyperFrames skills). Prod tests on 17 Dec: brag reel remade for $2.34, brag image
remade under the message-first rules ("Your desk is busy. / Calls still answered.").

Left for go-live, as listed on 18 Dec (some since done): review-link secret (POSTER_URL + POSTER_API_TOKEN here, ENGINE_API_TOKEN in the poster), LinkedIn
live in the poster (LINKEDIN_ORG_ID, LINKEDIN_TOKEN, LINKEDIN_VERSION, LIVE_PLATFORMS), people items (marketing
feedback, Zenoti figures, Instagram bio link, baselines). Then watch the first live runs and improve from use.
Small backlog: check-settings as root, a bigger subject in reels, quote an answer (not the disclosure) on stills.

Clock (22 Dec): every schedule time follows SCHEDULE_TIMEZONE (engine/config.py zone(); default US Central).
The team works Manila hours, so production sets Asia/Manila: research 6 AM, ideas 8 AM, reminder noon, pick
3 PM, Friday summary 4 PM, all Manila. The dashboard gets it at build time (Dockerfile ARG to
NEXT_PUBLIC_SCHEDULE_TIMEZONE). The poster's own posting time is separate.

History, oldest first:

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
    in reels/three-things: HyperFrames, 1080x1920, 28.3 s, every word a variable with a
    length limit. v4 (2026-12-08) is the one for marketing to judge: every answer is a
    fixed reply the demo line speaks word for word when the caller's words trip that
    refusal gate (the med spa clinical refusal; the ruled-out topic refusal for a
    discount; the demo tenant's own emergency script for skin gone white after filler).
    v1 and v2 showed lines the demo does not say in those situations; v3 showed answers 2
    and 3 too briefly to read. Waiting for marketing to judge v4 as the quality bar before
    more templates are built.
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
  - Render and automatic QA (engine/content/render.py), free: each scripted piece is
    claimed (scripted to rendering, one conditional update), the template is copied to a
    temporary folder with the day's text written in, `hyperframes check` must show no
    error and no layout warning the template was not reviewed for, then `hyperframes
    render` with strict variables, then ffprobe (1080x1920 h264, AAC sound, the template's
    length, the poster's limits). A crash, a timeout (which stops the CLI and everything it
    started) or a check that could not start its browser gets one more try; a QA problem
    fails the piece and its file is deleted. Each attempt writes its own file
    (piece-N-A.mp4) and every outcome is written only while the piece is still that
    attempt's, so a late run never undoes a newer one. The CLI gets a minimal environment
    (no keys, no database address). Failure emails are in plain words for everyone, with
    the technical output sent to Kenneth alone. A script still not rendered 3 days after
    its pick is failed, like a waiting one. The video sits in RENDERS_DIR, which is not
    kept across deploys: the hand-off step must render again when the file is missing.
  - Independent review 6 (render step): 2 bugs (a relative RENDERS_DIR broke every render
    outside Docker; a check whose Chrome never started failed the piece instead of
    retrying) and 7 smaller issues, all fixed with tests; 44 sabotage checks caught.
  - The image has Node 22, FFmpeg, Chrome's libraries, HyperFrames 0.10.22 (telemetry
    off) and its Chrome headless shell. CI's image job renders the template inside the
    image (`python -m engine render-test`). Locally: HYPERFRAMES_CMD="npx --yes
    hyperframes@0.10.22"; RUN_RENDER_TESTS=1 runs a real render in pytest.
  - Hand-off to the poster (engine/content/handoff.py), when GOOGLE_SERVICE_ACCOUNT_JSON
    (the engine's own service account, a Content manager on the "Brin social posts" shared drive,
    which holds only the poster's seven stage folders: agreed 2026-12-10) and DRIVE_ROOT_FOLDER_ID (the poster's root, holding Inbox) are set; without
    them rendered pieces wait and are failed 3 days after their pick, saying Drive is not
    set up. Each rendered piece is claimed (rendered to handing_off);
    the video must still be on this server with its recorded checksum, or the piece goes
    back to be rendered again. post.txt (platforms: all three; one caption per platform;
    no time, so an approved post goes out the next weekday at 9:00 AM Central) is read
    back with a copy of the poster's own reader and must give exactly the captions
    written. The folder ("2026-12-08 <idea title>") is built in "Content engine
    workspace" beside the poster's state folders (the poster never reads it), its id is
    saved the moment it exists, and the finished folder is moved into Inbox in one step.
    A retry first asks Drive where that folder is: in one of the poster's seven state
    folders means it reached the poster (sent, never twice); anywhere else means half
    built (thrown away, built again); no answer means look again next tick, never a
    guess, so a post the founder has is never reported as failed. Drive trouble gets 3
    tries (a deploy that cleared the video does not use one up); a post the poster's
    rules would refuse fails at once. Captions keep no spaces at line ends, as the poster
    trims them. Past 3 days a piece is failed unless its folder reached the poster; if
    Drive will not answer by then, Kenneth is alerted once and the engine keeps asking. Marketing is emailed what went to the founder: on-screen
    text, captions, the Drive link and how to withdraw it. Status with_poster. A piece
    not with the poster 3 days after its pick is failed and its video deleted.
    Tests run the poster's own reader and folder check on the engine's post.txt when
    ../brin-social-poster is checked out next to this repo (skipped in CI).
  - CI on PR #4 (render step): the image builds and renders the reel inside it
    ("three-things: OK, 28.3 s, 1.4 MB").
  - Following the poster (engine/content/tracking.py), first in each tick: Drive is asked
    where each post with the poster sits. Posted: the piece is posted and its idea
    published. Deleted: withdrawn. Needs fixing (an engine bug) or moved out of the
    poster's folders: Kenneth is told once. No answer: asked again next tick. Rejected:
    the poster's feedback.txt is read (it is written just after the move; 30 minutes are
    allowed, then the post goes to marketing; a note Drive will not hand over goes to
    marketing after 6 hours). One Opus call (content.feedback, claimed so only one read
    runs at a time, its outcome landing only while it still holds the piece) reads the
    founder's words, fenced as data (anything that would close the fence is taken out):
    changes, not post, or unclear. A passing outage is read again, 3 tries at most; a
    refusal or a bad answer goes to marketing at once, so a read is never paid in a loop.
      - Changes (at most 2 new versions): the piece goes back to waiting with the feedback;
        the script is written again with the feedback and the rejected version, through
        the same gate; rendered (its own file names); its files replaced in the same folder
        while it sits in Rejected, the poster's notes from that round included (the poster
        writes fresh ones, so a later rejection is never read with old words), and the
        folder moved to Inbox, which the poster takes as a new version. The new video's
        name carries its version (-v2), so arrival means: in a poster folder other than
        Rejected, holding this version's video. A new version gets 3 days from when the
        feedback is read.
      - Not post: the piece is dropped, its video deleted, and its idea turned down with
        the founder's words; the idea generator is shown turned-down ideas for a year.
      - Unclear, a third rejection, no feedback, or a new version that cannot be made or
        sent: left in Rejected for marketing (and Kenneth), with the feedback and the link.
    Marketing is told by email which of these happened. A post left with marketing is
    still watched for 30 days: if it goes out, its idea counts as published. "Not found"
    from Drive counts as deleted only while the poster's own folders are still visible
    (otherwise the engine has lost access and asks again).
  - Independent review 8 (tracking): 5 bugs and 6 smaller issues, all fixed with tests;
    15 sabotage checks caught. Tests can never build a real Anthropic client (a guard in
    tests/conftest.py fails any test that tries).
  - Weekly summary (engine/summary.py), Fridays 16:00 to 19:00 Central (the "weekly" slot, the
    first with a weekday filter), to Kenneth and the founder, free: ideas emailed and picked
    (by marketing or at 3 PM), fresh vs evergreen, research kept, every post started that week
    and what became of it (posted, with the founder, not approved and the founder's words,
    left with marketing and why, not made and why, still being made), pain points and formats
    posted, and spend this week and this month against the cap. Results per post are not
    counted yet (the tracked links are in place; the signup source is Phase 5). Stored before
    it is sent, so a mail outage only delays it; never sent twice for a week.
  - Image posts (4:5 JPG, 1080x1350): templates live in images/<id>/ as still HyperFrames
    compositions. The first, images/chat-card, is one call from the reel as a feed image:
    the rule as the headline, the product's chat card (the caller's question, the line's real
    answer and its tag), then the brand, the call to action and the link; the same look as
    the reel. Image ideas now get it (formats with no template still end as no_template).
    The script step takes each template's number of scenes and only its slots (no closing
    line is asked of an image). The renderer checks the copy with the day's text, takes one
    still at 0.5 s (hyperframes snapshot), makes it a JPG with FFmpeg (-q:v 2), and probes
    it: 1080x1350, JPEG, up to Instagram's 8 MB. The hand-off uploads it as image/jpeg under
    the poster's image rules (JPG, 8 MB, 4:5 to 1.91:1); the poster's own folder check
    accepts it. render-test and CI render every template, reels and images. A sample for
    marketing: images/chat-card/renders/chat-card-v1.jpg (not in git).
  - Second image template, images/three-things-card: the reel's end as a still (the closing
    line as headline; three rows, each a rule with the caller's try under it; the line's
    answers are not shown, but each question must still trip that line's refusal). Sample:
    images/three-things-card/renders/three-things-card-v1.jpg (not in git).
  - Template choice (PLAN.md, Topic 4): when a format has more than one template, the first
    script round shows each and the writer picks one by id; later rounds, the gate, the
    links (utm_content names it) and the render use the one chosen. A new version keeps the
    template the founder saw. Captions may quote what is shown and the real answers of the
    lines the post uses (a still may not show them), nothing else.
  - Third image template, images/pain-point-card: a template with no calls. The pain as the
    headline (the owner's words, paraphrased), what it costs them, then what the product
    does on its card ("With Brin Front Desk"). The script carries pain, detail and fix; a
    template only asks for (and checks) the fields it shows. The writer sees the idea's pain
    point from the knowledge base, and both the writer and the compliance reviewer see the
    Features and Proof Points: a claim about the product that is not there fails. Sample:
    images/pain-point-card/renders/pain-point-card-v1.jpg (not in git).
  - The sourced-stat card is not built: the only third-party figures (two Zenoti numbers in
    the knowledge base's Proof Points) are marked "TODO: confirm" before public use.
  - Go-live readiness: GO-LIVE.md (accounts, settings, the order to switch on, what to expect,
    how to stop). `python -m engine dry-run` puts one post per template through the real script
    checks, render and hand-off into a local stand-in for the poster's Drive (dry-run/<template>/),
    with a canned script ($0), a throwaway database and emails written to files. Run on
    2026-12-09: all four reached the stand-in Inbox, and the poster's own check_folder accepted
    every folder.
  - Turned-down ideas stay down: the idea gate's Opus review sees the turned-down list (the
    founder's words included) and marks an idea that is the same or close; such an idea is
    dropped at once, never rewritten. The same title (case and punctuation aside) is dropped
    before any call, in every round, so a rewrite cannot land on one. This covers banked ideas,
    which skipped the list before. Also fixed: a banked idea the gate dropped stayed in the bank
    and was offered, and paid for, every day for two weeks; a dropped copy now uses up its original.
  - Next: more templates once marketing has judged reel v4 and the three image samples.
- Research tool list (fixed 14 Dec 2026, first live run): every request of one gather
  conversation sends the same tools, with max_uses fixed at 4 searches and 3 fetches per
  request; the 8-search limit is checked between requests. Counting max_uses down made the
  API refuse every second turn, because Claude's earlier thinking is bound to the tool list.
- Ideas and captions (2026-12-17, Kenneth): the ideas step is told what every template can show
  (prompts.formats_block, read from the templates), so it stops proposing ideas none can make (the first live pick,
  14 Dec, ended no_template). When the editor agent makes such ideas, soften that GENERATE_SYSTEM line to a
  preference. Captions: "this is us, and this is how it helps you", lightly promotional, in step with the video;
  no "Did you know" openers and no disclaimers. Only an image's caption must repeat its on-screen text (the brand
  rule); a reel's caption tells the story in its own words. The storyboard and editor gates (branch brag-agent)
  still require every on-screen word in the captions: align them when that branch is merged.
- More templates (branch more-templates, 2026-12-15). Research: docs/research/template-market-research.md picks seven
  template shapes; docs/research/product-material.md holds the product's exact words and screens each may show (from
  brinfd origin/main a58152f), with what each cannot show yet (texting is off by default; no law pegs). The script model
  now takes any template's own fields: Template.fields are the slots beyond calls, time, closing, cta and url, written
  by the writer and asked for in the schema; Template.choices limits a field to fixed values; Template.fixed fills a
  slot with the product's words (lines.SAID: the two opening sentences and the demo's held line, checked against the
  product source); Template.hidden slots steer the composition and are never shown or repeated in captions. The
  compositions themselves are designed next with the brag skill (/brag --full: brag-slim drops HyperFrames).
  - Reel template "Fair question" (reels/fair-question, made with /brag --full; BRAG-PLAN.md and COMPOSITION-BRIEF.md
    beside it): three owner doubts, each answered with Features facts, a closing line and an end card with the
    landing page's "Demo line" header. 24.8 s, scenes=0, fields objection1..3 (56) and answer1..3 (90). Checked at the
    defaults and at every slot's longest text (no layout warning); the dry run reached the stand-in Inbox. Reel ideas
    now offer the writer both reels. Sample: reels/fair-question/renders/fair-question-v1.mp4 (not in git).
  - Reel template "The call you couldn't take" (reels/call-you-couldnt-take, /brag --full): the busy desk at a given
    time, the call on the demo card (one call, clinical or emergency line only: Template.lines), then the owner's
    Calls row as the portal draws it (24-hour stamp worked out in the page from the time, a hidden weekday choice, a
    made-up caller name, the kind and outcome labels code takes from the line: Line.kind and Line.outcome, checked
    against models.py) and the product's recommended next step (lines.SAID "routed", fixed). 26.6 s: over brag's 25 s
    so the emergency script and the closing line can be read. Ruled-out topics are kept out because the product gives
    them the same "clinical or emergency" next step. Sample: renders/call-you-couldnt-take-v1.mp4 (not in git).
  - Reel template "The first thing every caller hears" (reels/first-thing-callers-hear, /brag --full): the demo line
    types the product's two fixed opening sentences word by word (Template.fixed from lines.SAID identity and
    transcribed; the page builds the words from the declared text, so nothing else can be typed), underlining
    "virtual assistant" and "transcribed"; then two facts from the Features. 22 s. No law, no news peg, no compliance
    claim (the research's peg waits for legal review). Sample: renders/first-thing-callers-hear-v1.mp4 (not in git).
  - Image template "Monday morning" (images/monday-morning): the same three weekend calls as a phone's bare recents
    list and as the owner's Calls rows (made-up name, what they asked, the product's outcome label: one of
    templates.OUTCOMES). Each call's time and weekday are hidden choices that set the 24-hour stamps in both panels; any
    slot named *_time is now held to the "9:12 PM" form. Sample: renders/monday-morning-v1.jpg (not in git).
  - Reel template "Held for your approval" (reels/held-for-approval, /brag --full): the caller asks for a time (an
    ungated field: Template.ungated, it may trip no refusal), the demo line offers three times in the product's own
    shape (lines.OFFER_SHAPE, from scheduling.py) and holds the first (SAID "held"), then the Calendar request card
    (SAID "held_note") and Approve (SAID "approved"). Template.composed builds the offer, the caller's reply, the card
    title and "Asked for:" from hidden choices: half-hour times that fit every open demo day, Monday to Saturday, the
    demo's services, a "19 December" date that must be a real day for the weekday (any year in the next ten). The times
    must be distinct and in order. No text step: texting is off by default. 27.6 s. Sample:
    renders/held-for-approval-v1.mp4 (not in git).
  - Image template "Questions nobody answered" (images/questions-nobody-answered): the Assistant page's "From your
    callers" panel with its own lead paragraph (SAID gaps_lead, from assistant.html; the source check compares pages
    with their line breaks folded) and three caller questions (ungated: a refused question is not a missed one), each
    with "Save as a draft answer". No "asked n times" lines. Sample: renders/questions-nobody-answered-v1.jpg (not in
    git).
  - Image template "Coverage week" (images/coverage-week): a Monday to Sunday grid, 7 AM to 10 PM, drawn by the page
    from the demo practice's hours (seed.py default_hours(spa=True)): open hours "Your desk" with a midday busy band,
    every other hour "Your Brin line", and one closed day the writer picks (hidden choice) and names. Sample:
    renders/coverage-week-v1.jpg (not in git).
  - All seven templates from the research are built: 4 reels (fair-question, call-you-couldnt-take,
    first-thing-callers-hear, held-for-approval) and 3 images (monday-morning, questions-nobody-answered,
    coverage-week), each checked at its defaults and longest text and through the dry run. Next: marketing judges the
    samples in each folder's renders/; carousels (a poster change) would most help fair-question, monday-morning and
    questions-nobody-answered.
  - Second round, two more reels (branch more-reels):
    - "Only the prices you approved" (reels/prices-you-approved): the owner's approved price answer (shown as the
      owner's, because the line paraphrases answers and only its figures are enforced), the setup screen's rule (SAID
      answers_rule), and the fixed sentence the line says when a reply names an unapproved figure (SAID
      unverified_price, from grounding.py). The framing line between them is the reel's own (templates.GUARD_LINE).
      26 s; the writer writes only the hook.
    - "Set up from your website" (reels/setup-from-website): the setup screen's website field, "Read it now" and the
      product's progress lines, then the review screen's intro (SAID scan_intro), one found answer, Accept and the
      product's "... is now used on calls." (lines.ACCEPTED_SHAPE, checked against onboarding.py), and the closing line
      (the approved "Setting it up takes about five minutes."). 28 s.
  - Components and the composer (docs/PLAN.md Topic 9, step 1; branch components-composer): 14 scene components in
    reels/components/ (each file: scoped styles, markup and timeline, with __P__ prefix, __S__ start, __E__ exit and
    __C_name__ cue placeholders) on a shared page (base.html: tokens, the demo card and bubbles, the motion helpers).
    engine/content/components.py holds the catalog (slots, the product words code fills, reading floors per element,
    sound), the storyboard rules (opener first, end card last, a product-proof scene, 3 to 6 scenes, 15 to 30 s) and
    compose(), which writes an ordinary Template for the one piece. engine/content/storyboards.py has two rebuilds
    (call-you-couldnt-take, first-thing-callers-hear) and a catalog using every component; render-test renders them
    all.
  - The storyboard writer (Topic 9, step 2; branch storyboard-writer, on top of components-composer): with
    STORYBOARDS_ENABLED=1 (needs CONTENT_ENABLED=1), a reel idea that no template fits is not left unmade: one Opus
    call (engine/content/storyboard_writer.py, step content.storyboard; Opus, not Sonnet, Kenneth's choice 2026-12-15) writes a storyboard from the component catalog
    and the captions; storyboard_problems() and the caption checks run, then the same Opus review as templates; up to
    3 rounds. A passed piece has template "storyboard", its scenes and draft captions in Piece.script, its slot values
    in Piece.variables; the render step composes it again from the scenes inside the work folder (the same page the
    gate checked). A rejected storyboard is written again as a storyboard with the founder's feedback. The email to
    marketing and the feedback reader take the shown text from components.shown_of(). Its links carry
    utm_content=storyboard-<piece>.
  - Local note: in a folder whose path has spaces, the render tests fail (the fake CLI's path is split at spaces); run
    them from a substituted drive (subst R: "<repo>"). Three idea-bank tests fail on main as well, unrelated.
- Commands: python -m engine research-now [--again], research-report --days 7,
  check-settings (start.sh runs it first).
- Next: Kenneth sets ANTHROPIC_API_KEY, MONTHLY_SPEND_CAP_USD and
  RESEARCH_OPTIONS=A,B; run research-now once by hand and read the evidence;
  then the test week, then choose A or B. Phase 2 (ideas and email) after.

## Dashboard (branch dashboard, in progress)

- For Kenneth and the founder. Built like the poster: web/ is Next.js 16 (same versions, lockfile,
  fonts and React Bits registry as the poster's web/), the engine's FastAPI holds the rules behind a
  private JSON API (engine/dashboard/api.py, /api/dash/*). Next.js calls it from the server only, with
  X-Internal-Token (INTERNAL_API_TOKEN, made fresh at each boot; unset, the API answers 503).
- Sign-in: an emailed link (engine/dashboard/auth.py), only for OPS_EMAIL and FOUNDER_EMAIL. Same answer
  whatever the address; a link works once within 15 minutes, 5 an hour per address; a session lasts
  14 days in an HttpOnly cookie and ends when its address leaves the settings. Digests only are stored
  (migration 0008).
- Shows: spend against the cap, today's ideas and pick, posts with script, captions and the render,
  open alerts from the last 14 days (news to marketing left out), recent runs; pause and resume.
  Marketing's /pick and /suggest links and /health pass through Next.js unchanged.
- Screens (web/src/app/(dash)), cut down after a UI review (2026-12-09: about half the words):
  Overview (Magic Bento, four tiles: spend odometer with a Rubber Segment for today, 7 days or the
  month; today's pick or the countdown to 3 PM; latest posts; Engine: one status word, then only what
  needs a look, i.e. open alerts, switches that are off, a missed heartbeat, and Pause with Click
  Spark), Posts (Chroma Grid of stills, near full colour, filtered All / Waiting / Making / Posted /
  Stopped), a post (render, the founder's words, captions per platform, Withdraw; script, research
  and timeline folded under "Script and research"), Weekly (one row per week with its counts, the
  posts as cards with their status, and the founder's words under the post they are about; cards
  rise in on load, a row at a time; empty weeks fold into one line), Spend (by day with a table view,
  by step). The section links are a pill whose highlight slides to the current section (motion,
  reduced-motion aware). A skip link leads to the content.
- Piles (web/src/components/dashboard/pile.tsx): Posts and Weekly show posts as piles that unfold.
  Posts are grouped (Status, Type or Week, chosen in the Filter popover with which stages and types
  to show; the choice lives in the address, e.g. ?group=week&show=done); groups waiting on people
  start spread, finished ones as a fanned pile. Weekly folds each week to one line with a mini pile;
  this week starts open. Cards move between pile and grid with shared layout animations (motion);
  reduced motion skips them.
- Look: a quiet Dot Grid (React Bits, as in the poster) behind every page, and a light/dark switch
  in the header (next-themes, class based, light by default, kept in this browser): the icon morphs
  between sun and moon and the new theme grows as a circle from the switch (a view transition).
- States: a missing post or address gets an in-app "Nothing here" page; the engine not answering gets an
  in-app "The engine is not answering, nothing was changed" page with Try again (marketing's /pick and
  /suggest links get a small page in the engine's look instead); a used or expired sign-in link says so
  and offers a new one. Pause and resume confirm with a word that pops from the button (no toast, no
  banner: the Engine tile shows who paused and when); the remaining toasts sit bottom right, clear of
  the navigation. Pages refresh their data on returning to the tab and every 5 minutes while visible.
- Insights (/insights, engine/dashboard/views.py insights()): the last 12 weeks of how posts get through
  the founder: approval rate (posted of decided; left with marketing counts as decided), first-try
  approvals, median pick-to-posted and pick-to-founder time, cost per post this month, a stacked
  weekly chart (posted, turned down, still on its way; colours checked with the dataviz validator per
  theme, with a table view), approval per template and per pain point (named from the knowledge base),
  the founder's recent reasons, and marketing's picks against the 3 PM pick. Not audience results:
  reach and sign-ups wait on a source (the poster's platform IDs with insights permission; where
  sign-ups are recorded with their UTM tag).
- React Bits components in web/src/components/*.tsx (Click Spark, Counter, Dot Grid, Fuse Button, Magic
  Bento, Rubber Segment), copied from the registry and kept close to upstream; eslint.config.mjs
  turns the React Compiler rules off for those files only. Changed: Chroma Grid routes plain clicks
  through Next.js and has no demo photos (Unsplash); Magic Bento uses Brin navy and sizes tiles to
  their content in one column (phones). Gooey Nav, Folder Float, Bounce Cards, Animated List and
  Call Chip were tried and removed. Packages pinned exactly: @hugeicons/react and
  @hugeicons/core-free-icons (MIT, no install scripts).
- Withdraw (engine/dashboard/withdraw.py): the Fuse Button calls it only when its 6-second fuse burns out;
  Undo before then sends nothing. Not sent yet (waiting, scripted, rendered): withdrawn first, so no worker
  takes it; a half-built folder goes in the bin. With the poster: only while in Inbox or Waiting for
  approval, by putting its folder in the bin, which is the poster's own documented way to withdraw (it
  cancels the post and emails everyone). Busy, decided or finished posts are refused; Drive not answering
  changes nothing.
- Stills (/api/dash/posts/<id>/thumb): an image post is its own still; a reel's is a frame 3 s in, taken
  once with FFmpeg and kept next to the video.
- Packaging (2026-12-10): the Dockerfile builds web/ in its own stage into Next.js's standalone
  server; start.sh runs the engine on 127.0.0.1:8000, Next.js on $PORT and the worker (RUN_JOBS=1),
  with a fresh INTERNAL_API_TOKEN each boot for the first two only. Railway's start command,
  /health and domain are unchanged. CI: a web job (lint, types, build); the image job also checks
  the dashboard answers, /api/dash has no public address, and port 8000 is closed on the
  container's own address. Checked locally in Docker: sign-in by email link, HttpOnly session,
  empty states on an empty database. Phone widths (390) and light mode were checked with
  headless Chrome (HyperFrames' chrome-headless-shell driven over the DevTools protocol).
- Local run: FastAPI on 127.0.0.1:8000 with INTERNAL_API_TOKEN set, then in web/ `npm run build` and
  `ENGINE_URL=http://127.0.0.1:8000 INTERNAL_API_TOKEN=... npx next start -p 3000`. With
  MAIL_BACKEND=file the sign-in link lands in OUTBOX_DIR.

- Browser journeys (e2e/, 2026-12-10): pytest-playwright, as in the poster. The engine is served once
  behind a socket and each test plugs in a fresh engine; the Next.js production build starts once.
  Covered: sign-in (only the two addresses, a link works once, HttpOnly cookie, sign-out), pause and
  resume with the button sampled every 50 ms (it never moves), Withdraw's fuse and Undo, the posts
  filter kept in the address, Insights' tooltip and table, dark tiles after a reload, the engine down
  and Try again, and every page at 390 and 360 px (no sideways scroll, all five sections in the bar,
  24 px tap targets; chart bars are exempt because their table is beside them). Sabotage-checked:
  8 breaks, each failed its journey. CI runs them in an e2e job on Playwright's Chromium.
  E2E_SHOTS=<folder> saves a full-page screenshot of each phone page.
- Review link again (2026-12-14): on a post waiting for the founder, "Send the review link again"
  (engine/dashboard/review_again.py) asks the poster (POSTER_URL + POSTER_API_TOKEN, the poster's
  ENGINE_API_TOKEN) to email him a fresh review link; the poster checks the post is still waiting, allows
  one per post every 30 minutes, and answers with a status only, never a link, so the engine still cannot
  approve or publish. Poster side: POST /internal/review-again (brin-social-poster, branch review-again).
- Documentation (2026-12-10): README is the front door; docs/RUNBOOK.md for whoever looks after it (accounts,
  each email and what to do, pausing, changing keys and people, deploys, known situations); docs/ARCHITECTURE.md
  (processes, how a post travels, the tick, code map). The dashboard's Help page (/help, a round button floating in the bottom-right corner of
  every page, which leans toward a nearby cursor: React Bits Magnet; its label and the theme switch's are our
  own animated tooltips, components/dashboard/hover-tip.tsx, never the browser's title)
  is the founder's plain version: topics in a branched menu (React Bits BranchedMenu, with local changes kept on
  update: a controlled `active`, a group opening when its topic is chosen elsewhere, visible keyboard focus, and
  an aria-label), one topic shown at a time, each at its own address (/help#statuses); tests/test_dashboard.py fails if a status the engine shows is not explained
  there. Keep the runbook's email table in step with the subjects in the code.
- Signed-out guard (2026-12-10, found on Railway: a signed-out visitor saw the empty dashboard frame while
  the page redirected): web/src/proxy.ts sends any request without a well-formed session cookie to /sign-in
  (307) before anything is drawn, except /sign-in, /health, /pick/* and /suggest/* (and /api/, which stays
  404); the (dash) layout draws the frame only after the engine's /api/dash/me accepts the session (an
  engine that is down still gets the frame, each page showing Try again). No data was ever exposed: the
  engine checks the session on every data call. Journey: test_a_signed_out_visitor_never_sees_the_dashboard;
  3 breaks, each caught.
- Chart tables (components/dashboard/table-reveal.tsx): each chart's "Show as a table" opens with a
  turning chevron, a sliding panel and rows rising in one by one; hovering a row lights its bar in the
  chart above. Spend: a bar behind each amount, the top day marked, a total. Weekly: legend-coloured
  dots on real counts, zeros in the muted colour (still AA), "This week" marked, totals.
- Phone fixes from those journeys: the section bar spans the width on phones with tighter pills (it
  scrolls inside itself below about 330 px), the last week on Insights reads "Now" on phones, and
  "Show as a table", "All posts" and the founder's-reason links are at least 24 px tall.
- Rehearsal (2026-12-10), not in CI: a whole Friday through engine.tick.run_tick on the local
  Postgres with the test suite's Claude stand-in, a local Drive and the real renderer, the clock
  moved by hand: research 06:00, heartbeat 07:00, ideas email 08:00, marketing's emailed link at 10:30,
  script, render, QA and hand-off in that tick, the poster's Posted read next tick, reminder and 3 PM
  doing nothing, weekly summary 16:00. Replaying the day changed nothing. Then the real image with
  RUN_JOBS=1 against Postgres: the 5-minute cron fired on its own, two workers ran each tick once, a
  tick left "doing" blocked nothing, and a stop signal ended the service cleanly (exit 0). The
  missed-slot note now reads "no tick ran it ... (jobs were off or the worker was busy or down)".

- Research as needed (2026-12-10, branch research-as-needed): RESEARCH_MODE=daily (default, unchanged)
  or as_needed (engine/research/stock.py). The stock is every theme from the last 14 days, backed by
  evidence under 30 days old, that no idea has used (ideas keep cluster_id, dropped ones included).
  The 6 AM job then: stock under RESEARCH_STOCK_MIN_THEMES (10) or RESEARCH_MAX_GAP_DAYS (7) since the
  last research: research the pain points under 2 unused themes not searched in the last 3 days, else
  the usual rotation on the gap rule; otherwise news and competitors only once RESEARCH_NEWS_MAX_AGE_DAYS
  (3) old; otherwise skip, saying why. Ideas (morning and suggestions) draw from the stock in that mode,
  so each theme is used once. research-now always runs. The Friday summary counts skipped days.
  16 tests; 17 sabotages, all caught. Switch on after the A/B test week (GO-LIVE step 4).

## Known gaps

- The music bed in reels/three-things (assets/bgm/track.mp3) is from the HeyGen
  catalog; confirm its licence allows commercial posting before the first post.
- The Instagram bio link must carry its own UTM tag (utm_source=instagram); that is
  set by marketing in the Instagram profile, not by the engine.
- The image installs hyperframes@0.10.22 exactly, but its own dependencies (puppeteer-core
  and others) follow their ranges, so two image builds can differ slightly. CI renders inside
  every image built, which catches a breaking change; pin with a lockfile if one ever bites.
- While the poster is in its dry run (no platform live), an approved post's folder stays in
  Approved, so the engine keeps it as with the poster and never marks its idea published.
- Render memory on Railway: each render uses RENDER_WORKERS Chrome processes (default 2,
  about 256 MB each) beside the web process and the worker. Watch the first renders' memory;
  lower RENDER_WORKERS to 1 if the service restarts.
- Sourced-stat card: waits on the founder or Ramoel confirming the two Zenoti figures in the
  knowledge base (Proof Points, "TODO: confirm") for public use, with the source named.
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
