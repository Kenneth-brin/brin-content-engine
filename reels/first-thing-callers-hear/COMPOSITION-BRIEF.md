# Hyperframes Composition Brief: The first thing every caller hears

## Objective
A reusable 9:16 reel template: the product's two fixed opening sentences arriving on the demo line, then two product
facts. `BRAG-PLAN.md` holds the storyboard.

## Output
This folder (`reels/first-thing-callers-hear/`); renders in `renders/` (git-ignored). Vertical 1080x1920, 30 fps,
21.8 s fixed.

## Source Material
- The demo card and bubble: `reels/three-things/index.html`
- The sentences: `engine/content/lines.py` SAID "identity" and "transcribed" (greeting.py IDENTITY_LINE and
  DISCLOSURE_TRANSCRIBED, checked against the product source)

## Creative Direction
Polished; calm, plain, honest. No legal claim, no law named, no "compliant". Hook on frame 0, fully drawn.

## Visual Identity
As `reels/three-things`. Safe area: x 120 to 888, y 288 to 1248, x up to 780 below y 840.

## Variables
hook, identity, transcribed, fact1, fact2, cta, url, declared with maxLength. The two sentences are read from hidden
elements carrying `data-var-text` and set word by word into the bubble by the page itself (deterministic: no clock, no
random), so the words typed are always exactly the words declared.

## Audio
Bed `assets/bgm/track.mp3`; brag CC0 SFX (key presses, soft drops). No audio-reactive treatment.

## Gate
`npx hyperframes@0.10.22 check . --json` clean at the defaults and at the longest text; then
`python -m engine dry-run --template first-thing-callers-hear`.
