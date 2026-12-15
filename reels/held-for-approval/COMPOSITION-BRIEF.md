# Hyperframes Composition Brief: Held for your approval

## Objective
A reusable 9:16 reel template: a caller asks for a time, the demo line offers free times and holds one, and the owner
approves it on the Calendar page. `BRAG-PLAN.md` holds the storyboard.

## Output
This folder (`reels/held-for-approval/`); renders in `renders/` (git-ignored). Vertical 1080x1920, 30 fps, 27.6 s fixed.

## Source Material
- The demo card, bubbles and scrolling thread: `reels/three-things/index.html`
- The offer: `engine/content/lines.py` OFFER_SHAPE (scheduling.py's sentence), built by code from the writer's times
  and day; the caller's reply and the card's title and "Asked for:" line are built the same way
- Fixed product words: lines.SAID "held" (demo_brain.py), "held_note" (calendar.html), "approved" (calendar_page.py)
- The request card: the portal's `calendar.html` request (accent border and wash, the Brin mark, "Waiting for you", the
  "Request" pill with its dot, title and sub lines, the primary Approve button) (`docs/research/product-material.md`,
  section 4)

## Creative Direction
Polished; calm, plain, honest. Never "booked" or "confirmed" for a held time; no text to the caller. Hook on frame 0.

## Visual Identity
As `reels/three-things`; the request card in the portal's accent tone (#4356c9 border, rgba(96,120,234,0.08) wash),
Approve in the portal's button blue (#4f66d9). Safe area: x 120 to 888, y 288 to 1248, x up to 780 below y 840.

## Variables
hook, ask, t1, t2, t3, offer_day, offer_date, offer, reply, held, beat, caller_name, service, card_title, asked,
held_note, approved, closing, cta, url, declared with maxLength. Hidden slots (times, day, date, name, service) are
carried in hidden elements; the engine fills the composed and fixed slots before the render.

## Audio
Bed `assets/bgm/track.mp3`; brag CC0 SFX (drops, a key press, one click). No audio-reactive treatment.

## Gate
`npx hyperframes@0.10.22 check . --json` clean at the defaults and at the longest text; then
`python -m engine dry-run --template held-for-approval`.
