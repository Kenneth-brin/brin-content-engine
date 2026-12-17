# Brag Plan: The call you couldn't take (reel template)

Made with `/brag --full`, adapted for a template (see `reels/fair-question/BRAG-PLAN.md` for the adaptations). Research:
`docs/research/template-market-research.md`, template 1. Product words and screens:
`docs/research/product-material.md`, sections 5 and 8.

## What is this app?
Brin Front Desk: a virtual assistant that answers the calls a med spa cannot take, and only says what the practice
approved.

## The angle
The most common pain is not the empty office, it is the busy desk: the phone rings while the only person at the front
is with a client. This reel is that exact moment, then what happens instead of voicemail: the line answers in its own
real words, and the owner finds the call waiting in their Calls list with a clear next step. The product is the
resolution, never the subject.

## Hook (first 2 seconds)
Frame 0: the time, and the situation in big serif type ("Your desk is checking out two clients."), with a call ringing
under it from a number nobody can answer. Readable as a still: it is the poster frame.

## Key moments (the middle)
- The call lands on the demo line: the product's own chat card, the caller's question in their words, and the line's
  real fixed reply (the clinical refusal or the emergency script; code puts the words in). The tag "Passed to your
  team" pops when the product shows it. A short line is written under the card ("Answered while you were busy.").
- The card lifts away and the owner's Calls list takes its place: one row as the portal draws it (the time in 24-hour
  form and the weekday, the caller's first name and initial with a 555 number, the kind of call, the outcome pill), then
  "Recommended next step" and the product's own sentence.

## Outro / punchline
The closing line ("Nothing went to voicemail."), then the end card: lockup, "Front Desk", the "Demo line" header, the
call to action and the link.

## User flow worth showing
Call comes in while the desk is busy, so it is forwarded → the line answers with its real words → the owner sees the
call, labelled, with the next step.

## Tone
- Preset: polished
- Creative direction: calm, plain, honest; a med spa owner's peer
- Interpretation: one situation, held; the product's screens do the talking; nothing loud.

## Format: vertical, 1080x1920 at 30 fps
## Duration: 26.6 s (hook 3.0, the call 9.4, the Calls list 7.2, closing 3.9, end card 3.1). Over brag's 25 s on purpose: the emergency script (24 words) needs its 7.7 s, and an 8-word closing line needs about 2.9 s.

## Visual identity
The three-things reel's look: ground #faf7f1; ink #1e1810, #4a4036, #6b6257; card #fffdf8 with a #e6dfd3 border; the
gradient #17ead9 to #6078ea on small marks only; the portal's outcome pill (#4356c9 on a light periwinkle wash);
Fraunces 400 and Geist.

## Audio direction
- Role: warm bed with sparse accents. Music: the series' calm piano (`assets/bgm/track.mp3`), 0.7, fading out under the
  end card.
- SFX (brag's CC0 library): a soft drop as the card lands, a second as the Calls row is drawn, a key press as the line
  under the card and the next step are written, a soft drop on the end card's mark. No ring sound: the library has
  none that is not cartoonish, and the ring is drawn instead.
- Audio-reactive: none (landed things hold still).
- Restraint rule: no hits, no bells.

## Storyboard

### Scene 1: The busy desk: 3.0 s
The time in small type, the situation in big serif type, and a call chip under it ("(713) 555-0142" and "calling")
whose outline rings three times. Transition: the situation and the chip wipe out to the left.

### Scene 2: The call: 9.4 s
The demo card grows in with "Demo line" and the time in its header. The caller's question grows in, then the line's
reply, then its tag. The line under the card is written with its bar. Held so the longest reply (the emergency script,
24 words) can be read.

### Scene 3: In your Calls list: 7.2 s
The card lifts out of frame. "Calls" is written, then the row, then "Recommended next step" and the product's sentence.
Held to be read.

### Scene 4: Closing line: 3.9 s
The bar, then the closing line in big serif type.

### Scene 5: End card: 3.1 s
As in "Fair question".

## Variables (maxLength)
time 8 (like "9:12 PM"); situation 56; q1 60 (must trip the clinical or emergency refusal); a1 140 and tag1 28 (code:
the line's words); beat 32 (the line under the card); caller_name 20 (a made-up first name and initial); day (hidden:
Mon to Sun, the weekday under the time, chosen to fit the situation); kind1 32 and outcome1 28 (code: the Calls list's
own labels for that line); next 100 (code: the product's next-step sentence); closing 48; cta 40; url 32.
