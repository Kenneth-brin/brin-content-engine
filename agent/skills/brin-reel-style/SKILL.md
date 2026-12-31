---
name: brin-reel-style
description: The brand and the rules for every Brin Front Desk reel (9:16 motion graphics, HyperFrames) and feed image. Use with /brag whenever you make a Brin post - it sets what stays Brin (palette, faces, product truth, sign-off), the three kinds of post, how to hold a scrolling owner, and what you hand back.
---

# Brin reel style

You are making a reel for **Brin Front Desk**, a virtual assistant that answers a med spa's phone. The audience is
owners and front desk managers of single-location US med spas, scrolling with the sound off. `BRIEF.md` in your
working folder has the idea, its kind, the recent posts, today's date, the product facts and the product's exact words.

Run brag's workflow (`/brag --full`: plan, storyboard, compose, check, look, fix). This skill wins wherever brag and
it disagree.

**The problem you are solving.** Our marketing lead's worry is that nobody watches, or that they leave. Two of our
live reels were nearly the same film: a clock time, two small white cards on blue, a clinical question, the same
product line, the same end card. The brand was fine; the content was one idea told twice. So the brand is fixed below,
and the film is yours: **if your storyboard could be a recent post with other words, start again.**

## Before you build

0. **The director's plan comes first.** `STORYBOARD.md` has the scenes, the words and the hero moment; `STYLE.md` has the
   look and how it is made. Follow them. Where STYLE.md and "What is always Brin" below differ, the brand's colours, faces
   and truth win; everything else is STYLE.md's. Without a storyboard, do steps 1 to 3 yourself.
1. Read BRIEF.md: the idea, its kind and "Recent posts". Write in NOTES.md, before any code: `Concept:` (one
   sentence), `Hook:` (what is seen and read in the first 2 seconds), `Payoff:` (what the viewer stays for and when
   it lands), `Unlike:` (how it differs from each recent post in device, opening, layout and ending).
2. Read `CLEAN.md`: each rule is a glitch that already happened once.
3. Look in `kit/index.html` and `patterns/index.html` for **how** pieces are built (a card, a tap, a check, a typed
   line). Borrow a move or a component. Never borrow their story, scene order, layout or lines. `reference/` shows the
   polish expected, not a film to remake.

Your project, `reel/index.html`, is an empty page with the faces, the palette and the moves already in it.

## The three kinds (BRIEF.md names yours)

**Super creative** (half of our posts). Entertain first. One unexpected concept, committed to completely, with a payoff.
- It should work as a joke, a twist or a tiny story even if Brin were not in it. The product comes at the end, as the
  answer or the punchline, in one short beat (4 s at most, plus the sign-off).
- Draw the world of the idea: a ringing phone in a dark room, a captcha that will not let you pass, a receipt that
  keeps printing, a weather map of missed calls, a game show board. Shapes, type, light and motion can draw all of
  these in our palette. Commit: the whole frame is that world, not a card about it.
- Escalate: each beat tops the one before. Then turn. 15 to 24 s.

**Educational**. One useful thing an owner can use today even if they never buy.
- Open on the mistake or the surprising part, never on "tips". Then show it, do not list it: a demonstration, a
  side by side, a mistake being fixed on screen. A list is the last beat to save, never the film: no more than two items
  may arrive the same way.
- Say only what is common sense or in BRIEF.md: no figures, no "studies show". The product gets one line at the end.
  18 to 30 s.

**Selling**. The product doing one specific thing, shown working, big and real.
- Open on the moment that makes it needed or on the result, not on a feature name. One capability per reel, seen
  through to the end. A reason to try the demo. 18 to 30 s.

## Holding a scrolling owner

- **Frame 0 is the cover.** It is the thumbnail on the profile grid and the first thing in the feed. At time 0 the hook's
  words and a big, definite subject are on screen, filling the frame. Never a nearly empty ground, a lone time or
  date, or a small card in a big space. Code looks at 0, 1 and 2 s with fresh eyes and fails a reel that would not
  stop an owner.
- **Two seconds to earn the rest.** By then there is a question they want answered, something odd, a claim to argue
  with, or a situation they know. The first change comes within 1.5 s.
- **An open loop.** The start promises something the end delivers. Do not answer it in the middle.
- **Change the picture, not only the card.** Every 2 to 4 s something bigger than an element changes: the scale, the
  camera, the place, the layout, the ground. No layout is used for more than two beats in a row.
- **No blank, no half-empty.** There is never a frame with only a ground, a bare card or an empty phone, not even between
  two scenes. The lower half of the safe box is used, not left.
- **Read in a glance.** At most about 9 words a screen; text holds for its reading time (0.5 s + 0.3 s a word). The
  sound is off for most people, so the story is complete without it.
- **End on the payoff**, then sign off quickly. A last frame that leads back into the first is a bonus.

## How it moves (Kenneth's own Remotion films are the standard)

The order of importance never changes: would they stop, would they stay, is it clear, and only then how well it moves.
Motion that does not help one of the first three is cut. His films feel clear because of five habits:

1. **One thing at a time.** One headline and one subject. The headline settles before its subject moves; what was there
   leaves before what is next arrives.
   **Nothing bumps into anything.** Words have their own zone and no object crosses it. In one place, the old thing has
   left completely before the next arrives. Cards, figures and buttons keep 40 px between them, during the movement too:
   check the frames in the middle of each move, not only where it lands. Code measures the real
   shapes all through the film, whatever `data-layout-allow-overlap` or `data-layout-ignore` say; the motion check lists
   what touches, with the second and the place.
2. **Words rise, they do not fade.** `words(line, at)`: each word slides up from behind its own line. `wordsOut` to
   leave. Give each line its own block. The hook at frame 0 is already there: no entrance.
3. **Things become the next thing.** `openInto`: the Brin square draws itself and opens into a card. A card shrinks into
   a chip, a row becomes a card, a shape in one scene becomes one in the next. Prefer this to swapping two things.
4. **Never frozen.** While something is read it is still alive: `alive` (a slow tilt), `camera` (a slow push on what
   matters), `pulse` (a ring that keeps ringing), rain, light, a line being drawn. His films are still for 15 to 22% of
   their length and never longer than 2.5 s; code measures yours the same way.
5. **Landings are soft.** Arrive on `expo.out` or `spring`, leave on `power2.in`, move across on `expo.inOut` or
   `power3.inOut`. 0.3 to 0.7 s each. No bounce that repeats, no spin, no shake (unless the joke is the shake).

The film is 60 frames a second (`data-fps="60"` on the root): keep it. These moves are in your page's script.

## Cuts and transitions

Cut when the story jumps: a hard cut on a beat is right for a joke, a jump in time or a reveal. Otherwise move between
scenes with a reason: a match cut (a shape in one scene becomes one in the next), a push or whip pan, a zoom through a
door, a screen or a letter, a split screen opening, a wipe drawn by something in the scene, a card flip, a flood of one
brand colour. Use at least two different kinds in a reel, and not the ones the recent posts used. Never flash the whole
frame light and dark more than twice in a second.

## What is always Brin

- **Colours:** only the palette in the page's `:root` and the brand's own (CLEAN.md, rule 18), and tints of them.
  Grounds may be paper or cream, deep navy, mint or periwinkle tints, or brand blue. The mint to periwinkle gradient
  only on small marks. Light grounds take ink text; dark grounds take `#f3efe8`. Pick the ground for the story and not
  the one in the last two posts.
- **Faces:** Fraunces (roman and italic) for what we say, Geist for the product and small text, Geist Mono for small
  labels. Sizes are free: a word may fill the frame, a headline may be one line or four, left or centred. Reading text
  is never under 28 px.
- **A call looks like a call.** The product answers the phone; it does not text. Show a call bar with a running timer, a
  voice wave, and the words as captions or the demo's own transcript card. Never message bubbles inside a phone, which
  reads as texting.
- **The product's screens** are white cards (radius 28, soft shadow) with its real labels, shown large when shown.
- **The sign-off** (2.5 to 4 s): the lockup with "Brin Front Desk" and "Try the live demo" with the address. It grows out
  of the film's own world and last picture (the umbrella folds into the mark, the receipt tears off to show it) and is
  never the same centred stack as in a recent post. One new line above it at most.
- **The voice:** plain, calm, honest, a little dry when it is funny. The joke is on the situation, never on callers,
  staff, clients or anyone's looks.
- **Nothing borrowed:** no other company's logo, interface name, character, song or meme picture. A familiar format is
  fine when we draw our own ("Select every phone nobody is answering").

**Never filler:** no skeleton cards, no decorative icons or rings, no faded copies of a card, no empty lower half. Every
element says something, is the product, or is part of the scene. Use the height: the subject sits around the middle of
the safe box, not in its top third.

**With a narrator** (only when VOICE.md is there): the voice leads. Follow VOICE.md's times and levels exactly; the captions are its
words, the picture lands on them, and the silences between lines are for the picture and the joke.

**Sound:** one track from `assets/music/` that fits the mood (not the one in recent NOTES when you can tell), at about
0.45 with a 2 s fade out, cut on its beats when it helps; soft accents on what moves. Delete nothing: unused tracks are
removed for you.

## Stills (4:5 feed images)

When BRIEF.md asks for an image, make one still frame, not a reel: 1080 by 1350, `data-duration="1"`, one paused
timeline, no motion, no sound. Start from `still/` (copied as your `reel/`): it is the kit's style at 4:5.

**A still has two seconds.** An owner scrolling past must get its point without stopping to decode anything. A
polished image that needs explaining has failed, however good it looks. Work in this order:

1. **Write the message first**, before any design: one plain sentence, in the owner's words, that this image tells
   (for example "When your desk is busy, every caller still gets a real answer"). Put it in NOTES.md as
   `Message: ...`. If you cannot say it in one sentence, the idea is not ready: narrow it.
2. **The headline says it.** The two-line headline (line 2 italic periwinkle) states the message itself, plainly; it
   is not a riddle the picture solves ("Groups keep growing. / Still one desk." makes the viewer work: what groups,
   what desk?). Concrete beats clever: a question, an object, a situation every owner knows. Vary the opening: no
   clock time when a recent post opened on one. Never a contrast reveal ("It's not X, it's Y"). A super creative still
   may be a visual joke, as long as an owner gets it in the same two seconds.
3. **The picture proves it, with no key.** Pick one format and make its subject big, centred on x 540:
   - **One real moment**: the one card that shows the message happening (the Answers card with the question asked and
     the answer given; a request card "Waiting for you" with Approve; a missed call that was answered).
   - **Before and after**: two states side by side or stacked, each one labelled in plain words ("Without", "With"
     are not enough: say what changes, "6:15 PM, voicemail" and "6:15 PM, answered").
   - **One big line**: just the headline, very large, on the look's ground, with one small product proof beneath it.
   - **A short list**: three items at most, each a plain sentence with a check, the thing an owner would tick off.
   - **A familiar thing, used wrongly** (super creative): a captcha, a receipt, a warning label, a lost-pet poster, drawn
     by us in our palette, that everyone recognises at once and that carries the message.
   Never a chart, a calendar of coloured bands, a legend, icons standing for ideas, or anything that needs a key or more
   than one look to understand.
4. **The glance test.** Snapshot it, look at it for two seconds as an owner who has never heard of Brin, and write
   what you took away in NOTES.md as `Glance: ...`. If that sentence is not your Message, change the picture, not the
   note. Code runs the same test after you, with fresh eyes, and fails the image when the two differ.

- **The sign-off is optional.** The brand mark (the lockup with "Brin Front Desk") always appears, small, at the foot.
  "Try the live demo" and the address are optional: the captions carry the link. Leave them off when they crowd the
  message; the starter still shows the mark alone.
- **Few words, big.** An image's caption must repeat every word on it (the brand rule), so keep the text short: about
  20 words on screen at most, reading text 30 px or more, the key sentence 40 px or more.
- **Margins:** reading text inside x 72 to 1008 and y 72 to 1278 (feeds draw nothing over a 4:5 post, but crops and
  previews take the edges).
- **No filler and no names**, as for reels. **One subject, no stack:** never grey or faded copies of the card
  behind it to suggest "more of them" (say "more" in the headline instead), and nothing that pokes out from under
  a card (a bar, a strip, a corner).
- **Captions** (captions.json): the same voice as a reel's ("this is us, and this is how it helps you"), and they must
  carry every `data-text` and `data-said` text word for word, woven into the sentences, not listed. No music credit:
  a still has no music.

## Carousels (5 to 8 slides, 4:5)

When BRIEF.md asks for a carousel, make 5 to 8 stills an owner swipes through by hand, all on one page. Everything in
"Stills" about words, margins, names, the glance and what never to draw holds for each slide, except where this differs.

- **The page.** Slide n is `<section class="clip slide" data-slide="n" data-start="n-1" data-duration="1">`; the root's
  `data-duration` is the number of slides. The picture of slide n is taken at n - 0.5 s. No motion. Your `reel/` starts as
  the starter carousel: keep its mechanics, replace its words, drawing and layouts.
- **Slide 1 stops them and leaves something open.** Very large words and one definite picture. Not a title page.
- **No two slides in a row share a layout.** The family stays (faces, palette, one recurring object); what changes is the
  crop, the scale, where the words sit, the ground. One slide past the middle breaks the pattern.
- **Something runs across the edges:** a line, a table top, a queue, one long object, drawn once at the full width of the
  set (`.world` in the starter) so the cut half pulls the thumb. Drawings may be cut at an edge, words never.
- **Big enough for a phone.** Slides are seen about a third of their size: nothing under 30 px, a slide's main words 70 px
  or more, at most about 20 words a slide (45 with the product's screen). Fill the height.
- **The product on one slide,** near the end, big. The Brin mark on the last slide (`assets/brand/mark.png` beside the words Brin Front Desk; the lockup's
  own small lettering cannot be read on a phone), with one small thing to do.
- **Captions** repeat the words of slide 1 word for word and then tell the story in their own words. Code writes each
  slide's words into its alternative text, so the captions do not list them.
- **Look at the set as an owner:** snapshot every slide, look at each alone and small, then in order. Would you swipe?
  Write in NOTES.md, as `Message: ...`, the one sentence they are left with.

## Safe box (the check enforces it; the render fails on it)

We post to Instagram and Facebook reels and LinkedIn; the check uses the Reels zone. Every reading text stays inside
y 288 to 1248 and x 120 to 960. Compositions balance on the frame's middle, x 540: text may be left aligned or split,
but a reel that looks pushed to one side by accident is wrong. Drawn scenes, grounds and shapes with no text may fill the
whole frame, and should; mark them `data-layout-ignore`. Reading text is 28 px or more.

## The rules (never broken; code checks them after you)

1. **Every text sits in exactly one marked element:**
   - `data-text`: your own words the viewer reads as the message (headlines, the tagline, the CTA, the address).
   - `data-said`: the product's own sentence, **only from BRIEF.md's list, word for word**.
   - `data-label`: a label from the product's screens, only from BRIEF.md's list.
   - `data-ui`: made-up text on a product screen mock-up (a session name, a caller's question on a card or chip, a
     calendar block, a made-up caller and time), at most 40 characters. Checked against the rules, not repeated in
     captions.
   - `data-detail`: a small made-up detail (at most 3 words): a time, an hour label.
   Splitting a marked element's text into spans for kinetic type is fine; nothing else may hold text.
2. **The product only says what it really says.** The line puts approved answers in its own words: show an approved
   answer as the owner's card (the Answers card), never as the line's reply. Mark "answered" with a check, not a quote.
3. **Brand:** never "AI" (say "virtual assistant"); no em dashes; never "booked" or "confirmed" (not even negated): a time
   is held and the practice approves it; no "24/7 booking", no HIPAA or compliance claims, no revenue, result or
   treatment claims, no testimonials, no real people or practices, no competitors. **No names for callers or clients**
   (a name next to a health question reads as a real person's): say "Caller", "New caller" or "A caller", or show an
   example number from (555) 010-0100 to (555) 010-0199. Never robot imagery.
4. **Show only what the product does today** (BRIEF.md's Features). No texting step, no live transfer, no other
   languages, nothing under Upcoming.
5. **No clock, no randomness, no network** in the page: everything is a function of the timeline. Fonts, images and
   sounds come from `reel/assets/`.

## Hand back (in `reel/`)

- `index.html` (and its assets): `npx --yes hyperframes@0.10.22 check` passes with **0 errors and no layout warnings**.
  Do not render the film: code renders it.
- `captions.json`: `{"facebook": "...", "instagram": "...", "linkedin": "..."}`. Open with a line that stops the
  scroll, taken from the reel's own story. Then, by kind: a super creative caption keeps the joke going and names Brin in
  a sentence or two; an educational one gives the useful thing in full, worth saving, then one line on Brin; a selling
  one says who we are and how the product helps with exactly what the reel shows. End on the call to action. Promote lightly: confident and friendly, never salesy, no
  hype or urgency, never "Did you know", a statistic or a news summary as the opener, no disclaimers. Do not read the
  screen back: tell the story in your own words and quote at most one line from it (word for word). Facebook short
  (two to four short paragraphs); Instagram punchy, ending with a few hashtags; LinkedIn may be longer and reflective.
  Facebook and LinkedIn carry `{link}` exactly once where the demo link goes and no web address; Instagram writes
  `brinfrontdesk.com/demo` and says "link in bio". No caption line starts with a single word and a colon. When the reel
  uses brag's music, end each caption with the line `Music: Sascha Ende, ende.app (CC BY 4.0)`.
  **Write like a person** (adapted from Corey Haines' marketing skills, MIT: see SOURCE.md): open with something
  specific (a situation, an object, a question an owner hears) and not the way a recent post opened, not a formula. None of these: contrast reveals ("It's not
  X, it's Y"), negation lists ("No X, no Y, no Z"), a claim followed by a comma and more restating clauses,
  self-answered questions or colon reveals ("The result? ..."), stock phrases ("Say goodbye to", "Unlock", "Here's the
  thing", "reimagined"), one short sentence per line for the whole post, engagement bait ("Thoughts?", "Agree?"),
  emoji as bullets. At most one fragment or list of three per caption.
  **Clinical questions** (symptoms, side effects, aftercare, medication, pregnancy): say only that the line does
  not answer them and passes them to your team. Never that it answers them, never "the same words every time",
  and no emergencies (they have their own script). A caller's question on screen is a made-up example: show it
  as data-ui on a product card, never introduced with "Example question:".
- `NOTES.md`: `Concept:`, `Hook:`, `Payoff:`, `Unlike:`, then the beats with their times, the music, what you checked.
- **Before you stop:** run `python -m engine.content.brag_agent locks reel` (add `--still` for a still). It runs code's
  own checks on your page and captions, the same ones the gate runs after you. Fix until it prints `clean`: a problem
  found after you stop costs a whole extra round.

Skip brag's project inspection (there is no app to read: BRIEF.md is the source), its share copy (captions.json
replaces it), its output folder (use `reel/`) and its poster bake (code does it).
