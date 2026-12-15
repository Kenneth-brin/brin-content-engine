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
- **A turn that fits**: the circle wipe, the panel slide or a zoom-through; pick for the story, not by habit.
- Keep what makes the style: one continuous shot, depth, the product big and real, a change every 1 to 3 s.

## The grammar (measured from the reference)

- **One continuous shot, no cuts.** Things arrive, transform and hand over: a card shrinks into a pill, a pile breaks
  into chips, a focus frame opens into a card, a card turns into another. Never a hard cut, never a slideshow.
- **Two acts, two grounds.** The problem on **navy** (`#09111f`, a radial glow `#1a2448` behind the subject), the relief
  on **cream** (`#f9f4ef`, a mint glow top left, a periwinkle glow bottom right). The turn is a **circle of cream opening
  from the subject** (`clip-path: circle()`), about 0.9 s, at the story's turning point (about two thirds in).
- **The headline is always two lines, centred on the column**: line 1 in Fraunces roman (76 px, `#f3efe8` on navy, ink
  on cream), line 2 in **Fraunces italic periwinkle** (96 px, `#8e9bf6` on navy, `#4156cf` on cream). Short: 2 to 4
  words a line ("The same question. / *Again.*", "You approve / *in one click.*"). Each arrives out of a blur, rising,
  line 2 a beat after line 1, and leaves the same way upward. A new headline every 2.5 to 4 s.
- **A thread through the film**: a status pill at the top (the owner's session, "In session · Lip filler", a small
  progress bar) carried through the navy act, opening back into its card at the turn. Find this idea's equivalent.
- **Depth**: what is older steps back (smaller, blurred, dimmer); what is new lands in front, sharp. Piles, stacks,
  chips scattered at different depths.
- **The product, big and real**: the Answers card, the Calendar with striped busy blocks and the request "Waiting for
  you", Approve. White cards (radius 28, soft long shadow), monospace eyebrows (Geist Mono, uppercase, periwinkle
  `#4a5bd0`), green "On" and status pills.
- **Small proofs of action**: a green check popping on a chip, a highlight sweeping the key sentence, a slot glowing
  mint, a tap ripple on a button, a time chip flying into its slot.
- **The end**: the lockup springs in, "Brin Front Desk" typed in Fraunces, a two-line tagline (roman, then italic
  periwinkle), the "Try the live demo →" button pops, the address types out in Geist Mono with a blinking caret. Hold
  at least 2 s after the last word lands.
- **Pace**: 25 to 32 s, something changes every 1 to 3 s, nothing sits still for long; text still holds for its
  reading time (0.5 s + 0.3 s a word).
- **Sound**: an upbeat bed from brag's library at about 0.45 with a 2 s fade out (credit it: see Hand back), soft
  accents on what moves (a drop as a card lands, a click on a press, a key press as a card opens).

## Safe box (the check enforces it; the render fails on it)

Every reading text stays inside y 288 to 1248, and x 120 to 888 above y 840, x 120 to 780 below it. So work on a column
x 120 to 840 centred on x 480, as the kit does: cards 720 wide at x 120, headlines centred in it. Decoration with no text
(grounds, glows, rings, the focus frame) may go anywhere; mark it `data-layout-ignore`. Reading text is 28 px or more.

## The rules (never broken; code checks them after you)

1. **Every text sits in exactly one marked element:**
   - `data-text`: your own words the viewer reads as the message (headlines, the tagline, the CTA, the address).
     Every caption repeats these.
   - `data-said`: the product's own sentence, **only from BRIEF.md's list, word for word**. Captions repeat these too.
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
   treatment claims, no testimonials, no real people or practices, no competitors. Callers are made up (first name and
   initial); phone numbers, if any, use 555. Never robot imagery.
4. **Show only what the product does today** (BRIEF.md's Features). No texting step, no live transfer, no other
   languages, nothing under Upcoming.
5. **No clock, no randomness, no network** in the page: everything is a function of the timeline. Fonts, images and
   sounds come from `reel/assets/`.

## Hand back (in `reel/`)

- `index.html` (and its assets): `npx --yes hyperframes@0.10.22 check` passes with **0 errors and no layout warnings**.
  Do not render the film: code renders it.
- `captions.json`: `{"facebook": "...", "instagram": "...", "linkedin": "..."}`. Each caption repeats, word for word
  and in order, every `data-text` and `data-said` text the reel shows that a reader needs (the headlines, the product
  sentences, the tagline, the CTA), then the link. Facebook and LinkedIn carry `{link}` exactly once where the demo link
  goes and no web address; Instagram writes `brinfrontdesk.com/demo` and says "link in bio" and ends with a few
  hashtags. Quote only texts shown on screen. No caption line starts with a single word and a colon. When the reel
  uses brag's music, end each caption with the line `Music: Sascha Ende, ende.app (CC BY 4.0)`.
- `NOTES.md`: a few lines: the angle, the beats with their times, the music, what you checked.

Skip brag's project inspection (there is no app to read: BRIEF.md is the source), its share copy (captions.json
replaces it), its output folder (use `reel/`) and its poster bake (code does it).
