# Hyperframes Composition Brief: Fair question

## Objective
A reusable 9:16 reel template for the Brin content engine: three owner objections about virtual receptionists, each
answered in plain words with product facts. See `BRAG-PLAN.md` for the storyboard (the creative contract).

## Output
- Composition directory: this folder (`reels/fair-question/`), as every engine template is laid out
- Renders: `renders/` (git-ignored); the engine renders its own copies with the day's text
- Format: vertical, 1080x1920, 30 fps
- Duration: 24.4 s, fixed (variables cannot change it; the engine's QA checks the length)

## Source Material
- Product: Brin Front Desk (`docs/product-knowledge-base.md`: Features, Brand, Do Not Say)
- Look and conventions: `reels/three-things/` (index.html, SPEC.md): fonts, colours, safe area, the write and unwrite
  grammar, the end card
- Real product element: the "Demo line" header with a live dot, from the landing page's phone
  (`docs/research/product-material.md`, section 8)
- Copy that must appear verbatim: the call to action and the link come from variables; the default text is in
  `BRAG-PLAN.md`

## Creative Direction
- Tone preset: polished
- Creative direction: calm, plain, honest; a med spa owner's peer, not a launch hype reel
- Hook: frame 0 shows objection 1 in big serif type, fully drawn (no entrance on frame 0)
- Outro: the closing line, then the end card
- Avoid: generic SaaS language, abstract filler, hype, numbered labels, small caps labels other than the product's own,
  the word "AI", em dashes, robot imagery, anything that moves while it is read

## Visual Identity
- Background #faf7f1 flat; text #1e1810, #4a4036; link #4356c9; gradient #17ead9 to #6078ea at 135deg on small marks only
- Fraunces 400 (objections, closing, call to action); Geist 500 (answers, labels); local font files in `assets/fonts`
- Safe area for every word: x 120 to 888, y 288 to 1248 (as the three-things reel)

## Variables
Every changeable word is a composition variable with a maxLength, declared on `<html data-composition-variables>` and
shown through `data-var-text` (the engine reads the limits from there): objection1..3 (56), answer1..3 (110), closing
(48), cta (40), url (32). The layout must hold the longest allowed text without leaving the safe area.

## Audio
- Bed: `assets/bgm/track.mp3` (the series' calm piano, from the three-things reel), 0.7, fade out under the end card
- SFX: brag's CC0 library only (`keyboard/keypress-*.wav` on each answer, `interface/drop_001.ogg` on the end card mark),
  copied into `assets/sfx/`
- Beat sync: `npx hyperframes@0.10.22 beats .`; at most one lock (the end card), natural timing elsewhere
- Audio-reactive: none (brand rule: landed things hold still)

## Gate
`npx hyperframes@0.10.22 check . --json` with no errors and no unreviewed layout warning, at the longest text and at
the defaults; then the engine's own render test (`python -m engine render-test --only fair-question`).
