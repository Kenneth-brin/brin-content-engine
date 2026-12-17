---
name: brin-reel-style
description: The house style and the rules for every Brin Front Desk promotional reel (9:16 motion graphics, HyperFrames). Use with /brag whenever you make a Brin reel - it overrides brag's tone, look and delivery defaults with the style of Kenneth's reference reel, the kit that rebuilds it, the product's exact words and the brand rules.
---

# Brin reel style

You are making a promotional motion graphic reel for **Brin Front Desk**, a virtual assistant that answers a med spa's
phone. The audience is owners and front desk managers of single-location US med spas, scrolling with the sound off;
the goal is that they try the live demo. `BRIEF.md` in your working folder has the idea, today's date, the product
facts and the product's exact words.

Run brag's workflow (`/brag --full`: plan, storyboard, compose, check, look, fix). This skill wins wherever brag and
it disagree: the look, the tone, the rules and what you hand back are set here.

## Look first

1. Look at every frame in `reference/` (`ref-<seconds>.jpg`): Kenneth's own reel, the target. Your reel must look like
   it belongs next to that one.
2. Read `kit/index.html`: that reel rebuilt in HyperFrames with the product's real words, at the safe sizes. Every
   piece you need is in it, named and commented. Your project starts as a copy of the kit in `reel/` (assets
   included): reuse its CSS, its moves (`lineIn`, `headline`, `rise`, `recede`, `pop`, `gone`, `check`, `typeOut`) and
   its components, and change the story, the words and the timing to tell this idea.
3. Read `patterns/index.html`: more pieces in the same style, each checked: a missed-call notification opener, the
   clinical refusal on the demo card, the Calls list with its next step, the opening words typed over a voice wave, the
   website review with Accept, a second end card, and three more transitions (zoom-through, card flip, a cream panel
   sliding up).
4. Read `CLEAN.md` and keep every rule in it. Each one is a glitch that already happened once.

## Be creative (the kit is a vocabulary, not a script)

The reels go out daily: they must not look like copies of each other. For every reel:
- **Its own thread**: a device carried through the film that belongs to this idea (the reference uses the owner's
  session; a holiday reel used a "Closed · Back Jan 4" card). Never reuse the kit's thread as is.
- **Its own signature moment**: at least one piece the kit and the patterns do not have, invented for this idea in the
  same visual language (white cards, mono eyebrows, the two grounds, the brand gradient as accent). Build it to the
  same rules and look at it twice.
- **Its own headlines**: never the kit's lines. Two lines, short, specific to the idea, in the owner's world.
- **Its own look**: pick one of the looks below for this idea (see "Looks"). The reference's navy to cream is one
  of them, not the default.
- **A turn that fits**: the circle wipe, the panel slide, a zoom-through, a card flip or a colour wash sweeping across;
  pick for the story and the look, not by habit. A reel may also have no turn at all (see the looks).
- Keep what makes the style: one continuous shot, depth, the product big and real, a change every 1 to 3 s.

## The grammar (measured from the reference)

- **One continuous shot, no cuts.** Things arrive, transform and hand over: a card shrinks into a pill, a pile breaks
  into chips, a focus frame opens into a card, a card turns into another. Never a hard cut, never a slideshow.
- **A look of its own, always Brin's.** Each reel picks one look (below). What never changes: the brand's colours
  only, Fraunces and Geist (Geist Mono for eyebrows), white product cards, the mint to periwinkle gradient only on small
  marks (a dot, a bar, a ring, a check), and large areas only in the brand's colours or in tints of them at about 6 to
  18 percent. Light grounds take ink text; dark grounds take `#f3efe8` or `#f4f1ea` text.
- **The headline is always two lines, centred on the column**: line 1 in Fraunces roman (76 px, light on a dark
  ground, ink on a light one), line 2 in **Fraunces italic periwinkle** (96 px, `#8e9bf6` on dark, `#4156cf` on
  light). Short: 2 to 4
  words a line ("The same question. / *Again.*", "You approve / *in one click.*"). Each arrives out of a blur, rising,
  line 2 a beat after line 1, and leaves the same way upward. A new headline every 2.5 to 4 s.
- **A thread through the film**: a status pill at the top (the owner's session, "In session · Lip filler", a small
  progress bar) carried through the first act, opening back into its card at the turn. Find this idea's equivalent.
- **Depth**: what is older steps back (smaller, blurred, dimmer); what is new lands in front, sharp. Only real
  content gets depth (the earlier calls, the questions asked): never cards made up just to fill a pile.
- **The product, big and real**: the Answers card, the Calendar with striped busy blocks and the request "Waiting for
  you", Approve. White cards (radius 28, soft long shadow), monospace eyebrows (Geist Mono, uppercase, periwinkle
  `#4a5bd0`), green "On" and status pills.
- **Small proofs of action**: a green check popping on a chip, a highlight sweeping the key sentence, a slot glowing
  mint, a tap ripple on a button, a time chip flying into its slot.
- **The end**: the lockup springs in, "Brin Front Desk" typed in Fraunces, a two-line tagline (roman, then italic
  periwinkle), the "Try the live demo →" button pops, the address types out in Geist Mono with a blinking caret. Hold
  at least 2 s after the last word lands.
- **Pace**: 25 to 32 s, something changes every 1 to 3 s, nothing sits still for long; text still holds for its
  reading time (0.5 s + 0.3 s a word). Never the same card for more than two beats: a third try of the same thing is
  filler; move the story on instead.
- **Big subject, nothing extra.** A frame feels full because its subject is big, not because it is decorated. The
  product, when it is the subject, is large: cards 720 wide, their text 34 px and up, the key sentence 40 px or more,
  zoomed in when it matters; headlines at their full size. The only background is the look's ground and its soft colour
  washes. **Never filler:** no placeholder or skeleton cards (grey bars standing in for text), no outline symbols or
  icons that are not part of the story (a giant voicemail sign, rings, circles), no stacks of faded cards that say
  nothing. Every element on screen either says something or is the product. Leave breathing room around the subject
  (at least 40 px between cards, headlines and pills) rather than crowding.
- **Sound**: an upbeat bed from brag's library at about 0.45 with a 2 s fade out (credit it: see Hand back), soft
  accents on what moves (a drop as a card lands, a click on a press, a key press as a card opens).

## Looks (pick one per reel; vary them from reel to reel)

| Look | Grounds | When it fits |
|---|---|---|
| **Night to paper** (the reference) | navy `#09111f` with a `#1a2448` glow, then cream `#f9f4ef` opening as a circle from the subject at the turn | a clear problem, then relief |
| **All paper** | warm paper `#faf7f1` throughout; mint and periwinkle washes (tints) drift behind the cards; no turn, the story builds on one ground | calm, product-forward stories: setup, approved answers, a list filling in |
| **Brand blue** | a deep brand blue `#4356c9` act (headlines `#f4f1ea`, line 2 `#8e9bf6`), then paper sliding up as a panel | bold, confident claims: what it will not do, the first words every caller hears |
| **After hours** | the product's dark theme `#0a1220` throughout, cards glowing white, a mint accent on what is answered; ends on a paper end card | night, weekends, holidays, the call nobody could take |
| **Mint morning** | paper with a large mint tint wash (about 12 percent) that sweeps across at the turn into a periwinkle wash | mornings, fresh starts, the Monday list, before you open |

You may mix within a look (a dark card on paper, a paper card on blue), but keep to one look per reel. Never two
reels in a row in the same look when you can help it: BRIEF.md may name recent looks.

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
   what desk?). Concrete beats clever: a time, a question, a situation every owner knows ("It's 7:40 PM. / Someone
   wants a price."). Never a contrast reveal ("It's not X, it's Y"), never a pun.
3. **The picture proves it, with no key.** Pick one format and make its subject big, centred on x 540:
   - **One real moment**: the one card that shows the message happening (the Answers card with the question asked and
     the answer given; a request card "Waiting for you" with Approve; a missed call that was answered).
   - **Before and after**: two states side by side or stacked, each one labelled in plain words ("Without", "With"
     are not enough: say what changes, "6:15 PM, voicemail" and "6:15 PM, answered").
   - **One big line**: just the headline, very large, on the look's ground, with one small product proof beneath it.
   - **A short list**: three items at most, each a plain sentence with a check, the thing an owner would tick off.
   Never a chart, a grid, a calendar of coloured bands, a legend, icons standing for ideas, or anything that needs a
   key or more than one look to understand.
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

## Safe box (the check enforces it; the render fails on it)

We post to Instagram and Facebook reels and LinkedIn; the check uses the Reels zone. Every reading text stays inside
y 288 to 1248 and x 120 to 960. **Centre everything on the frame's middle, x 540**: work on a column x 180 to 900, as
the kit does (cards 720 wide at x 180, headlines centred in it). A reel that looks pushed to one side is wrong. Decoration with no text
(grounds, glows, rings, the focus frame) may go anywhere; mark it `data-layout-ignore`. Reading text is 28 px or more.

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
- `captions.json`: `{"facebook": "...", "instagram": "...", "linkedin": "..."}`. Each caption is a short, warm
  introduction to Brin Front Desk that goes with this reel: open with a line that stops the scroll, taken from the
  reel's own story; then who we are and how the product helps the owner with exactly what the reel shows ("this is us,
  and this is how it helps you"); end on the call to action. Promote lightly: confident and friendly, never salesy, no
  hype or urgency, never "Did you know", a statistic or a news summary as the opener, no disclaimers. Do not read the
  screen back: tell the story in your own words and quote at most one line from it (word for word). Facebook short
  (two to four short paragraphs); Instagram punchy, ending with a few hashtags; LinkedIn may be longer and reflective.
  Facebook and LinkedIn carry `{link}` exactly once where the demo link goes and no web address; Instagram writes
  `brinfrontdesk.com/demo` and says "link in bio". No caption line starts with a single word and a colon. When the reel
  uses brag's music, end each caption with the line `Music: Sascha Ende, ende.app (CC BY 4.0)`.
  **Write like a person** (adapted from Corey Haines' marketing skills, MIT: see SOURCE.md): open with something
  specific (a time, a situation, a question an owner hears), not a formula. None of these: contrast reveals ("It's not
  X, it's Y"), negation lists ("No X, no Y, no Z"), a claim followed by a comma and more restating clauses,
  self-answered questions or colon reveals ("The result? ..."), stock phrases ("Say goodbye to", "Unlock", "Here's the
  thing", "reimagined"), one short sentence per line for the whole post, engagement bait ("Thoughts?", "Agree?"),
  emoji as bullets. At most one fragment or list of three per caption.
  **Clinical questions** (symptoms, side effects, aftercare, medication, pregnancy): say only that the line does
  not answer them and passes them to your team. Never that it answers them, never "the same words every time",
  and no emergencies (they have their own script). A caller's question on screen is a made-up example: show it
  as data-ui on a product card, never introduced with "Example question:".
- `NOTES.md`: a few lines: the angle, the beats with their times, the music, what you checked.
- **Before you stop:** run `python -m engine.content.brag_agent locks reel` (add `--still` for a still). It runs code's
  own checks on your page and captions, the same ones the gate runs after you. Fix until it prints `clean`: a problem
  found after you stop costs a whole extra round.

Skip brag's project inspection (there is no app to read: BRIEF.md is the source), its share copy (captions.json
replaces it), its output folder (use `reel/`) and its poster bake (code does it).
