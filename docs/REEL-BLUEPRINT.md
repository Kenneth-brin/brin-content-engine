# Reel blueprint

How to make a Brin Front Desk reel that is clean, true and on brand. For the video editor agent, for anyone building a
new template, and for a person making a reel by hand. Not a skill: a set of directions to follow.

The workflow is adapted from the `/brag` skill (latent-spaces/brag), which designed every reel in `reels/` from
December 2026 on: plan the story before touching code, earn the first two seconds, give every line time to be read,
show the real product, and let the HyperFrames check be the gate. Everything below is rewritten for this product, its
brand and its rules, with what building those reels taught us.

Read alongside: `docs/product-knowledge-base.md` (facts, brand, Do Not Say), `docs/research/product-material.md` (the
product's real words and screens), `engine/content/lines.py` (the only product words a reel may show),
`engine/content/templates.py` (how a reel becomes a template), and any `reels/*/BRAG-PLAN.md` as a worked example.

---

## 1. The rules that are never broken

These win over every creative choice in this document.

1. **The product only says what it really says.** Any words shown as the product's (the line speaking, a screen's
   label, a sentence on a page) come from `lines.py` (`LINES`, `SAID`, `OFFER_SHAPE`, `ACCEPTED_SHAPE`), filled by code.
   Never write the product's words yourself, never reword them, never shorten them except at a sentence end.
2. **Show only what the product does today.** No texting step (off by default), no live transfer, no multiple
   locations, no other languages, no payments, nothing under Upcoming in the knowledge base.
3. **The line paraphrases ordinary answers.** Never show an approved answer as the line's exact words. Show it as the
   owner's approved answer (the Answers list), or use a fixed line instead.
4. **The brand rules:** never "AI" (always "virtual assistant"); no em dashes; never "booked" or "confirmed" for a time
   the practice has not approved; no "24/7 booking"; no "replaces your receptionist"; no HIPAA or compliance claims; no
   revenue, result or treatment claims; no testimonials or customer names; no competitor named or attacked; a
   third-party statistic only with its source named.
5. **Fictional people only.** A made-up first name and last initial, a 555 number. Never a real caller, never the
   demo fixtures' names, never a quote from a real person's post.
6. **Every word on screen is in the captions.** The engine checks it. Hidden slots (a weekday that only steers a
   stamp, a photo choice) are the only exception.
7. **Nothing is published by the engine.** Every reel goes to the founder in the social poster.

If an idea cannot be told inside these rules, it does not become a reel: say why instead.

---

## 2. Before you build: answer the rubric

Write the answers down (a `BRAG-PLAN.md` in the reel's folder). If you cannot answer one, you are not ready to build.

1. **What is the one thing the viewer should believe afterwards?** One sentence, in plain words. ("The line cannot be
   talked into medical advice.")
2. **Which pain point does it serve?** A PP number from the knowledge base, or the research theme.
3. **What is the hook?** The first frame, readable as a still, that makes a med spa owner stop. Decide this first.
4. **What real product moment proves it?** A screen or a fixed line from `product-material.md`. Every reel shows at
   least one; a reel of only claims is not allowed.
5. **What is the shortest version that lands?** Count scenes and words before choosing a length.
6. **What do the words on screen say, exactly?** Draft every line; mark which are the product's (code-filled) and which
   are the writer's.
7. **What should it sound like?** Usually the series' calm piano bed and a few soft accents.
8. **What changes from post to post?** These become slots, each with a maximum length.
9. **What must it never show?** List the traps for this idea (a clinical claim, a price not on screen, "booked").

---

## 3. The shape of a reel

The default arc, which every reel so far follows:

```
Hook (frame 0, 2-3 s) → Proof (the product doing its thing, 6-12 s) → Payoff (a rule, a closing line, 2-4 s) → End card (3.1 s)
```

Proven shapes in `reels/`:

| Shape | Example | Use when |
|---|---|---|
| Three tries, three refusals | three-things | the idea is about what the line will not do |
| Doubt and answer, three times | fair-question | the idea is an owner's objection |
| The moment, then the owner's view | call-you-couldnt-take | missed calls, the busy desk, after hours |
| The product's words, typed | first-thing-callers-hear | trust, disclosure, being told the truth |
| Ask, offer, hold, approve | held-for-approval | booking, the owner in control |
| The rule and its enforcement | prices-you-approved | wrong prices, made-up answers |
| A flow through real screens | setup-from-website | setup effort, getting started |

Keep to **one idea per reel**. Two good points make two reels.

---

## 4. Timing

Work in frames at 30 fps (`const F = 1 / 30`) and write the frame numbers in comments.

- **Frame 0 is the hook, fully drawn.** No fade-in, no entrance on frame 0: it is also the thumbnail.
- **Reading time.** Every line the viewer must read stays fully visible (entered, not leaving) for at least
  **0.5 s + 0.3 s per word**; a short label at least 0.8 s. Count the longest text a slot allows, not the default.
  The check warns when a line is cut short (`line_unread`): fix it by holding longer, never by shortening the product's
  words.
- **Fast in, then hold.** Entrances take 8 to 14 frames; the pace comes from motion, never from pulling text away early.
- **Mark deliberate holds.** A scene that is still on purpose while a long line is read gets `data-hold`; otherwise
  the check flags a dead stretch.
- **Length.** Aim for 18 to 25 s. Go to 30 s only when a product sentence needs the reading time (the emergency script
  is 24 words, the price cut-off line 30), and say so in the plan. The engine refuses less than 3 s.
- **The end card.** 3.1 s. The link is written last and stays settled for at least 2 s before the reel ends.
- **Clips and lanes.** Every timed element has `data-start` and `data-duration`; a clip's duration covers its exit
  wipe. Two clips on the same `data-track-index` must not overlap: alternate lanes when one scene wipes out as the next
  arrives.

---

## 5. Layout

- **Frame:** 1080 x 1920 (reels), 1080 x 1350 (feed images, one still taken at 0.5 s).
- **Safe area (reels):** every word between x 120 and 888 and y 288 and 1248, and **left of x 780 below y 840** (the
  platforms' button rail). Text blocks that run below y 840 are 660 px wide.
- **Type floor:** 28 px for anything meant to be read (pills and labels included). Display lines in Fraunces 56 to
  96 px; body in Geist 30 to 52 px.
- **Build the end state first.** Lay every scene out at its most visible moment, then animate into it.
- **Let content stack.** When a block's height depends on the text (a Calls row with a long name, a card with a long
  answer), put the blocks in a flex column so what follows moves down. Fixed `top` positions under variable text will
  overlap at the longest text.
- **Keep pills and numbers whole:** `white-space: nowrap` on pills, phone numbers and stamps.
- **Balance line breaks** (`text-wrap: balance` on headlines, `pretty` on body) so a lone "AM" or word never sits on a
  line by itself.

---

## 6. Look

The look of `reels/three-things`, which every reel shares:

| Token | Value | Use |
|---|---|---|
| ground | `#faf7f1` | flat background: no texture, no gradient, no vignette |
| ink | `#1e1810`, `#4a4036`, `#6b6257` | text, secondary text, labels |
| card | `#fffdf8`, border `#e6dfd3`, radius 44 px, soft shadow | the product's cards |
| bubble | `#f4efe6` | the line's speech bubble |
| accent | gradient `#17ead9` to `#6078ea` at 135 deg | **small marks only**: live dots, 10 px bars, tag bars, underlines |
| link | `#4356c9` | the demo link; the portal's accent pills |
| button | `#4f66d9` | the portal's primary buttons |
| good | `#14702f` | "On", "Accepted", "Approved" |

- **Fonts:** Fraunces 400 for display lines, Geist 400 to 600 for everything else, from `assets/fonts` (never a CDN).
- **Product surfaces, drawn as the product draws them:** the demo card ("Demo line" with its live dot, "Caller" and
  "Brin" labels); the Calls row (24-hour stamp and weekday, name with the number dimmed, outcome pill); the Calendar
  request (accent border and wash, "Waiting for you", the "Request" pill, Approve); the Answers row with "On"; the
  website review screen; the "From your callers" list. Their exact labels are in `product-material.md`.
- **Never:** robot imagery, stock photos of people, numbered labels, small caps labels other than the product's own,
  the logo docked in a corner, three cards in a row, decoration that means nothing.

---

## 7. Motion

One grammar across the series: words are **written**, not faded.

| Move | How | Frames |
|---|---|---|
| write | clip-path wipe left to right, `power2.inOut` | 14 |
| unwrite | the same wipe out to the left, `power2.in` | 10 |
| bar | `scaleX` 0 to 1 from the left, `power2.out` | 10, starting 6 after its line |
| grow (bubbles, tags) | scale 0.9 to 1 and opacity 0 to 1 from the tail corner, `back.out(1.6)` | 8 |
| card lands | scale 0.96 to 1 and opacity, `power3.out` | 12 |
| card lifts away | `y: -900`, `power3.inOut` | 20 |
| chat scroll | the old exchange moves up out of view as the next comes up | 18 |
| press (buttons) | scale to 0.94 and back (`yoyo`, `repeat: 1`) | 8 |
| typing | per-word opacity steps, or `steps(n)` on a clip-path | 2 to 4 a word |

- **Landed things hold still.** No drift, no breathing, no pulsing, no audio-reactive motion.
- **Never fade-and-slide-up anything.**
- **Deterministic only:** no clock, no random. Build every tween synchronously and register one paused timeline on
  `window.__timelines["main"]`.

---

## 8. Sound

- **Bed:** `assets/bgm/track.mp3` (the series' calm piano), volume 0.7, `data-fade-out="1.6"`, the whole length. Its
  commercial licence is an open item in `GO-LIVE.md`.
- **Accents:** a few, soft, from brag's CC0 library (Kenney.nl and "Keyboard Soundpack #1" by unicae_games, no credit
  needed). Copy only the files used into the reel's `assets/sfx/`.

| Moment | File | Volume |
|---|---|---|
| a card or row lands | `interface/drop_001.ogg`, `drop_002.ogg` | 0.55 |
| a line is written, typing | `keyboard/keypress-0NN.wav` (vary the take) | 0.45 to 0.6 |
| a button is pressed | `interface/click_002.ogg` | 0.7 |
| the end card's mark | `interface/drop_001.ogg` | 0.55 |

- Put each sound at the **start** of its motion, give it its real length as `data-duration`, and keep overlapping
  sounds on separate lanes.
- **Restraint:** four to seven accents in a reel. No bells, hits, whooshes or music swells.

---

## 9. Words

- **The hook** is a plain statement or the owner's own question: "It never makes up a price." "Callers pick a time.
  You approve it." Never a hype line, never a number you cannot source.
- **The writer's lines** use only facts from the knowledge base's Features and approved Proof Points.
- **The product's lines** come from `lines.py`, filled by code: never typed into a slot by the writer.
- **Framing lines** that connect scenes (such as "A figure you never approved is cut off. It says this instead:") are
  the reel's own words: plain, accurate to what the code does, and fixed in the template.
- **The call to action** points at the demo: "Hear it answer before you decide." and `brinfrontdesk.com/demo`.
- Short sentences. Peer to peer. The practice is always in control ("you approve").

---

## 10. From reel to template

A reel becomes reusable when its changeable words are slots.

- Declare every slot on `<html data-composition-variables='[...]'>` with an `id`, a `label` and a `maxLength`; escape
  apostrophes in that JSON as `&apos;`. Show each through an element with `data-var-text="<id>"` and no child tags.
- In `templates.py`, register the template and say what code fills:
  - `fixed`: a slot holding the product's words (from `lines.SAID`);
  - `composed`: a slot built from a product sentence shape and other slots;
  - `choices`: a slot limited to a list (weekdays, services, outcome labels, half-hour times);
  - `hidden`: a slot that steers the page and is not shown as text;
  - `lines`: the refusal lines a call may use; `ungated`: fields that must trip no refusal.
- Write the `description` for the script writer: what each scene shows, what each slot is for, and what it must never
  say.
- New fixed product words go into `lines.SAID` with their source, and the product-source test must pass when the
  product repo is checked out next to this one.

---

## 11. Check, look, then hand over

1. `npx hyperframes@0.10.22 check . --json` in the reel's folder: **no errors**, and no layout warning the template has
   not accepted on purpose (accepted ones are listed in `accepted_warnings` with the reason).
2. The same check on a copy filled with **every slot's longest text** (the realistic worst case: code-filled slots
   with the longest product line they can hold).
3. **Look at the frames.** `npx hyperframes snapshot . --at <seconds>` at each scene's settled moment, at the defaults
   and at the longest text. A passing check has missed stretched buttons and a line spilling past a card; only the
   frames show them.
4. `python -m engine dry-run --template <id>`: the script checks, the render, the automatic QA and the hand-off into a
   stand-in poster Inbox, with nothing paid or sent.
5. Tests for the template in `tests/test_content.py` and a passing `pytest` and `ruff check`.
6. Keep the sample render in `renders/` (not in git) for marketing to judge.

---

## 12. Things that went wrong before

| Symptom | Cause | Fix |
|---|---|---|
| The check reports `template_literal_selector` (an error) | a template literal inside `querySelector` | plain IDs and string joins |
| The engine cannot read the variables | an apostrophe ended the single-quoted attribute | `&apos;` in the JSON |
| Text overlaps the block under it at long text | a fixed `top` under variable-height content | stack in a flex column |
| A pill or button stretched tall | a flex row with `min-height` and default stretch | `align-items: flex-start` |
| A line runs past its card | an absolutely positioned span with no width | anchor it: `left: 0; right: 0` inside a positioned box |
| A legend swatch took a grid block's style | the same class name used in two places | scope rules (`.col .busy`) |
| `outside_safe_zone` on a card header | the header caught mid-lift as the card leaves | accept it for that selector, with the reason |
| `line_unread` on the last line | the end card started too late | start it earlier or lengthen the reel |
| A page starts with stray characters | Windows PowerShell 5.1 wrote a byte-order mark | write files as UTF-8 without BOM |

---

## 13. The checklist

- [ ] The rubric is answered in `BRAG-PLAN.md`
- [ ] One idea, one hook on frame 0, at least one real product moment
- [ ] Every product word comes from `lines.py`, filled by code
- [ ] Nothing shown that the product does not do today
- [ ] Every line holds 0.5 s + 0.3 s a word at its longest text; the link holds 2 s on the end card
- [ ] Safe area, the 780 px rule below y 840, the 28 px floor
- [ ] Written, not faded; landed things hold still; no clock, no random
- [ ] The bed and four to seven soft accents
- [ ] The check is clean at the defaults and the longest text; the frames are looked at
- [ ] The dry run reaches the stand-in Inbox; tests and lint pass
