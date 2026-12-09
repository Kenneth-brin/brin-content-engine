# Review: three-things v1 (2026-12-08)

Rendered: renders/three-things-v1.mp4, 1080 x 1920, 30 fps, 24.5 s, H.264 + AAC, 1.2 MB.

## Checks
- `hyperframes check`: passes with no errors or warnings (lint, runtime, layout, motion,
  contrast, craft, audio). The composition is one file on purpose: template variables reach
  only the root composition.
- Every word inside the safe area every platform leaves clear (y 288 to 1248, x 120 to 888,
  x up to 780 below y 840). All text 28 px or larger except the product's own "Caller" / "Brin"
  labels (20 px, decorative, as on the product page).
- Contrast AA everywhere (ink-3 darkened to #6b6257 for the labels).
- Reading time: every bubble and line held at least 0.5 s + 0.3 s a word; the first refusal's
  3.1 s pause is marked as a deliberate hold.

## Frames looked at (from the rendered file)
- f0: the hook reads on its own: the card with the caller's question, and the question in
  large type where the rule will be written. Never black, no logo.
- f90: the refusal, the "Passed to your team" tag and "No medical advice." written under it.
- f450: the third try and "Always says / what it is." (balanced breaks, no orphan).
- f600: the three rules together and the closing line.
- f720: the end card: the Brin lockup, "Front Desk", the call to action and the link.

## Fixed during review
- Frame 0 was weak (only a small bubble): added the big-type hook.
- "Always says what it / is." left an orphan: balanced line breaks on every headline.
- Text sat in the platforms' UI zones: rebuilt the layout inside the safe area.
- The closing line was on screen 1 s: now held 2.9 s.

## Sound (measured, not heard)
- Music: catalog track, calm evening piano, entered at its first beat (no quiet intro),
  1.6 s fade under the end card. Its loudest moment (18.0 s) lands on the closing line.
- Effects (bundled library): a soft pop on the tag; a key tick one frame after each rule and
  the closing line start to be written, alternating two takes.
- Mix: -16.1 LUFS integrated, true peak -3 dB, no clipping; the ticks are detected at 2.1, 8.4,
  14.1, 17.1 and 18.1 s, where the rules are written.

## Open
- Marketing judges this as the quality bar before more templates are built (PLAN.md, Phase 3).
- Captions for posting must repeat every word shown (brand rule); written by the script step.

## v2 and v3 (2026-12-08): the product's real words

- v2: answer 1 is the med spa clinical refusal (policy/profiles/med_spa.py), the line a
  med spa caller and the demo hear; v1 showed the generic fallback.
- v3: the independent review of the script step found that answers 2 and 3 (the price
  fallback and the identity line) are not what the demo says when asked those
  questions: the voice model words those replies itself. Scenes 2 and 3 now use fixed
  gate replies: "Can I get a discount on lip filler?" gets the ruled-out topic refusal
  (assistant.gate_check), and "My lip went white after filler. Is that normal?" gets the
  demo tenant's own emergency script (seed.py). Rules: "No deals you never approved."
  and "Emergencies go to 911." Check and snapshots clean; renders/three-things-v3.mp4.

## v4 (2026-12-08): time to read the answers

- The check measured answers 2 and 3 (24 and 25 words) on screen 4.6 s and 3.9 s, under
  their reading floors (5.8 s and 6.0 s). Scene 2 is held 1.5 s longer and scene 3 2.3 s
  longer, so they are on screen about 6.1 s and 6.2 s; both holds carry data-hold. The reel
  is 28.3 s (inside the 30 s track and the 15 to 30 s target).
- The stack and the closing line moved 3.8 s, so the closing line no longer meets the
  track's loudest moment (18.0 s); the ticks still mark each rule and the closing line.
- GSAP is a local copy (assets/vendor/gsap-3.15.0.min.js, the file HyperFrames 0.10.22
  bundles), so a render on the server never depends on a CDN.
- Check: no errors; known warnings only (one file on purpose; the card's header caught
  mid-lift as it leaves the frame). Worst-case text (every slot at its limit) passes the
  layout check too.
- Mix: -16.2 LUFS integrated, true peak -3.0 dB. renders/three-things-v4.mp4.
