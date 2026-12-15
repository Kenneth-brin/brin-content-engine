# Hyperframes Composition Brief: The call you couldn't take

## Objective
A reusable 9:16 reel template: a call the busy desk cannot take, answered by the demo line in its real words, then
found in the owner's Calls list with its next step. `BRAG-PLAN.md` holds the storyboard.

## Output
This folder (`reels/call-you-couldnt-take/`); renders in `renders/` (git-ignored). Vertical 1080x1920, 30 fps, 26.6 s
fixed.

## Source Material
- The demo card and bubbles: `reels/three-things/index.html` (the landing page phone: "Demo line", "Caller", "Brin")
- The Calls row: the portal's `calls.html` list row (stamp with 24-hour time and weekday, name with the number dimmed,
  a sub line, pills) and the outcome pill's accent tone; `call_detail.html`'s "Recommended next step" heading
  (`docs/research/product-material.md`, section 5)
- Product words, put in by code: the line's reply and tag (`engine/content/lines.py` LINES), the kind and outcome
  labels (Line.kind, Line.outcome), the next-step sentence (lines.SAID "routed")

## Creative Direction
Polished; calm, plain, honest. Hook on frame 0 (the situation, fully drawn). Avoid hype, invented product text, numbered
labels, robot imagery, fade-and-slide-up entrances, anything moving while it is read. Fictional caller only: a made-up
first name and initial, a 555 number.

## Visual Identity
As `reels/three-things` (SPEC.md LOOK). Safe area: x 120 to 888, y 288 to 1248, and x up to 780 below y 840.

## Variables
Declared on `<html data-composition-variables>` with maxLength, shown through `data-var-text`: time, situation, q1, a1,
tag1, beat, caller_name, day, kind1, outcome1, next, closing, cta, url. The 24-hour stamp is computed in the page from
`time` (deterministic, no clock).

## Audio
Bed `assets/bgm/track.mp3` (0.7, fade out); brag CC0 SFX in `assets/sfx/` (drop_001, drop_002, keypress); no
audio-reactive treatment.

## Gate
`npx hyperframes@0.10.22 check . --json`: no errors and no unreviewed layout warning, at the defaults and at the longest
text; then `python -m engine dry-run --template call-you-couldnt-take`.
