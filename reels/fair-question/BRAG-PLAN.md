# Brag Plan: Fair question (reel template)

Made with `/brag --full`, adapted for a template: the composition lives in this folder (the engine copies
`index.html`, `assets/` and the config files), every changeable word is a composition variable with a length limit, and
there is no share copy (the engine writes one caption per platform). Research behind it:
`docs/research/template-market-research.md`, template 2.

## What is this app?
Brin Front Desk: a virtual assistant that answers the calls a med spa cannot take, and only says what the practice
approved.

## The angle
Med spa owners have doubts about anything automated answering their phone, and those doubts are the fastest-growing
theme in 2025-2026. Competitors answer them with dollar math and "24/7". This reel answers them the way a peer would:
the owner's question in their words, then a plain answer made only of what the product actually does. The product's
rules are the hero, not a promise.

## Hook (first 2 seconds)
Frame 0 already shows the first objection in big serif type, in quotation marks: the owner's own doubt, readable as a
still (it is also the poster frame). "What if a caller asks about a reaction?"

## Key moments (the middle)
- Three objection and answer pairs. Each objection is held long enough to read, then the answer is written in under it,
  left to right, beside a short gradient bar: the product answering back.
- Each pair is wiped out to the left before the next is written in: the same "written, not faded" grammar as the
  three-things reel, so the series reads as one brand.
- Defaults, all from the knowledge base's Features:
  1. "What if a caller asks about a reaction?" / "Clinical questions are always refused and passed to your team."
  2. "What if it quotes the wrong price?" / "It cannot quote a price you have not published."
  3. "Will callers feel tricked?" / "Every call opens by telling the caller it is a virtual assistant."

## Outro / punchline
"Fair questions. Plain answers." Then the end card: the landing page's "Demo line" header with its live dot, the call
to action "Hear it answer before you decide." and brinfrontdesk.com/demo.

## User flow worth showing
None as a flow: this reel answers doubts rather than demonstrating a call (the three-things reel and "The call you
couldn't take" do that). The real product element is the "Demo line" header from the landing page's phone, on the end
card, inviting the viewer to call it.

## Tone
- Preset: polished
- Creative direction: calm, plain, honest; a med spa owner's peer, not a launch hype reel
- Interpretation: few scenes, long holds, nothing loud; the doubt is treated with respect and answered without hype.

## Format: vertical, 1080x1920 at 30 fps
## Duration: 24.4 s (three pairs at about 6.2 s, closing 2.2 s, end card 3.4 s)

## Visual identity (from the product)
- Background: #faf7f1 (warm paper), flat
- Accent: the brand gradient #17ead9 to #6078ea at 135deg, only on small marks (the answer bar, the live dot)
- Text: #1e1810; secondary #4a4036
- Link: #4356c9 (the demo link only)
- Display font: Fraunces 400; body font: Geist 500
- Strongest visual element: big Fraunces type on paper, the 10 px gradient bar, the "Demo line" live dot

## Audio direction
- Role: warm bed with sparse, polished accents
- Music: the series' bed (`reels/three-things/assets/bgm/track.mp3`, calm evening piano), for one sound across the
  series. Its licence is already an open item in GO-LIVE.md. The brag tracks are upbeat and need attribution (CC BY), so
  they are not used.
- Music treatment: from frame 0 at 0.7, fading out under the end card.
- Music cue guidance: detected at composition time with `npx hyperframes beats`; lock the end card's arrival to one
  strong beat within 0.15 s if one is near. Answer reveals keep natural timing (readability first).
- Audio-reactive treatment: none. The brand's motion rule is that landed things hold still (no breathing, no glow).
- SFX posture: sparse; brag's CC0 library: one soft key press as each answer starts to be written, one soft drop as the
  end card's mark lands. Sources (both CC0, no credit needed): `assets/sfx/keypress-*.wav` from "Keyboard Soundpack #1"
  by unicae_games (OpenGameArt); `assets/sfx/drop_001.ogg` from Kenney.nl.
- Restraint rule: nothing loud, nothing on every word, no bell or impact hits.

## Storyboard

### Scene 1: Pair 1 (the hook): 6.2 s
The first objection is on screen from frame 0. At 1.6 s the answer is written under it with its bar.
Sequential/interaction: the answer is written left to right (14 frames), then held about 4 s.
Audio intent: settle the viewer; the bed starts at a bar line.
Audio-coupled idea: a soft key press as the answer starts.
Music: calm evening piano.
Transition mood: soft wipe out to the left → Scene 2

### Scene 2: Pair 2: 6.2 s
The second objection is written in, held, then its answer is written under it.
Sequential/interaction: same grammar as scene 1.
Audio-coupled idea: a soft key press on the answer.
Transition mood: soft wipe → Scene 3

### Scene 3: Pair 3: 6.2 s
Same as scene 2.
Transition mood: soft wipe → Scene 4

### Scene 4: Closing line: 2.2 s
"Fair questions. Plain answers." written in big serif with the bar above it.
Transition mood: clean → Scene 5

### Scene 5: End card: 3.4 s
The Brin lockup is carried in; "Front Desk" as live text; the "Demo line" chip with its live dot; the call to action;
the link. Holds about 2.4 s.
Audio-coupled idea: one soft drop as the lockup lands.

**Music mood for this video:** calm, warm
**Audio summary:** one quiet piano bed under three soft key presses and a final soft drop, fading out under the end
card.

## Variables (maxLength)
objection1, objection2, objection3: 56. answer1, answer2, answer3: 110. closing: 48. cta: 40. url: 32.
Rules for the script writer (in the template's description): objections are an owner's doubts in plain words, never a
real person's quote; every answer uses only facts from the knowledge base's Features and approved Proof Points; a
doubt about the voice is answered only by inviting them to hear the demo, never with a quality claim; a wish to reach a
person is answered with the team calling back (there is no live transfer).
