# SPEC: "Three things it will not do, whoever asks" (storyline A, the 9:12 PM caller)

GOAL:    the viewer believes, from watching it happen, that this phone line cannot be talked
         into medical advice, an unapproved price or pretending to be a person, and wants to
         hear it for themselves (the demo).

OUTPUT:  HyperFrames, 1080 x 1920, 30 fps. A TEMPLATE: every word below marked {var} is a
         composition variable filled from the day's approved script (variables cannot change
         the length, so each has a maxLength that fits its window).

TIME:    planned 24.5 s x 30 = 735 frames; now 28.3 s = 849 frames (v4: scenes 2 and 3 held longer
         so their answers can be read). index.html holds the current timings; the frame numbers
         in SHOTS and QA below are the original plan. Music bed: calm evening keys, 80 to 92 BPM, picked from the
         catalog after sign-in; the three rules and the closing line land on strong beats
         (re-time to `npx hyperframes beats` once the track is chosen).

LOOK:    the product's own demo card from brinfrontdesk.com (Frontend/static/css/demo.css and
         the landing page's "Demo line" phone), nothing invented beside it.
         ground: #faf7f1 flat, no texture, no gradient, no vignette.
         ink: #1e1810; ink-2 #4a4036; ink-3 #8a7f72; line #e6dfd3; card #fffdf8; bubble (line) #f4efe6.
         accent: the brand gradient mint #17ead9 to periwinkle #6078ea at 135deg, ONLY on the
         live dot, the "Passed to your team" tag's 10 px bar, the 10 px rule under each rule
         line and the end card mark. #4356c9 only for the demo link on the end card.
         display: Fraunces 400, rules 112 px, line height 1.0, tracking -0.03em, left aligned.
         body: Geist 400/500, bubbles 34 px, line height 1.35; labels Geist 500 22 px uppercase
         tracking 0.12em (the product's own "Caller" / "Brin" labels, nothing else in caps).
         card: x 108 to 972 (864 wide), top 232, radius 44, border 2 px #e6dfd3,
         shadow 0 28px 60px -24px rgba(30,24,16,0.22). Bubbles: radius 30, tail corner 10,
         max 80% of the card, caller right in ink with paper text, line left on #f4efe6.

OBJECTS: the phone card: header "Demo line" with a live dot, the time {time} at right in
         Geist 26 px tabular; a caller row "Answered after hours" (ink-3, 24 px) and
         "New caller" (Fraunces 34 px); the thread; the tag "Passed to your team" (product
         wording, models.py). The end card: the Brin mark (assets/brand/mark.png, 300 px wide)
         with "Front Desk" as live text in #177087 Fraunces 64 px (the product lockup's rule).

MOTION:  enter (bubbles): grow from the tail corner, scale 0.9 to 1 and opacity 0 to 1 in
         8 frames, ease back.out(1.6), caller from bottom right, line from bottom left.
         rule: written, not faded: a left to right clip-path wipe in 14 frames, ease
         power2.inOut; its 10 px gradient bar draws 6 frames later in 10 frames.
         rebuild: the thread scrolls up like a real chat (y, 18 frames, power2.inOut) and the
         old rule wipes out to the left in 10 frames; nothing fades and slides up.
         closing: the card lifts and shrinks to scale 0.52 (top anchored) in 20 frames
         power3.inOut; the three rules re-set at 84 px and wipe in, 6 frames apart.
         end card: the mark is carried in from the card's position (scale 0.8 to 1, 16 frames
         power3.out), "Front Desk" and the lines wipe in 6 frames apart. Landed things hold
         still: no drift, no breathing.

SHOTS:   S1 f0 to f195 (0 to 6.5 s): frame 0 already shows the card at {time} with the
              caller's {q1} ("Is Botox safe while I'm pregnant?"). f18 the line's {a1} grows
              in (the med spa clinical refusal, verbatim from policy/profiles/med_spa.py). f60 the "Passed to your team" tag
              pops. f78 {rule1} "No medical advice." is written under the card. Hold.
         S2 f195 to f375 (6.5 to 12.5 s): the thread scrolls up, rule 1 wipes out. f213 {q2}
              ("Can I get a discount on lip filler?"), f240 {a2} (the ruled-out topic refusal,
              verbatim from assistant.gate_check), f282 {rule2} "No deals you never approved." Hold.
         S3 f375 to f540 (12.5 to 18 s): scroll, wipe out. f393 {q3} ("My lip went white
              after filler. Is that normal?"), f418 {a3} (the demo's own emergency script,
              verbatim from seed.py), f450 {rule3} "Emergencies go to 911." Hold.
         Every answer is a fixed reply the demo line speaks word for word when the caller's
              words trip that refusal gate (emergency, then clinical, then ruled-out topics).
         S4 f540 to f630 (18 to 21 s): the card lifts and shrinks; the three rules stack under
              it; f594 {closing} "Three things it will not do, whoever asks." is written.
         S5 f630 to f735 (21 to 24.5 s): the end card: mark carried in, "Front Desk", {cta}
              "Hear it answer before you decide.", {url} "brinfrontdesk.com/demo". Holds 2.5 s.
         Sound: the bed from f0 (entered at a strong bar, not its intro); a soft key tick as
         each rule and the closing line are written (two takes, rotated); one pop on the tag;
         a short fade under the end card, ending on a bar line.

SAFE:    every word between y 168 and y 1330; nothing readable below 1330 (the platform's
         caption and buttons) and none under the right-hand rail (x > 960 below y 900).

BANNED:  the generic list in hyperframes/references/spec.md, with the brand exception used
         only as the product uses it: paper ground and Fraunces yes; italic accent words,
         numbered labels, small mono caps labels other than the product's own, pill chips
         other than the product's tag: no. Also: robot imagery; the word "AI"; any claim not
         in the knowledge base; text that moves while it is read; three cards in a row;
         the logo docked in a corner; a fade-and-slide-up entrance on anything.

QA:      f0 (the hook reads on its own, no black, the caller's question legible);
         f66 (refusal and tag visible); f100 (rule 1 fully written); f300 (rule 2);
         f470 (rule 3); f610 (the three rules and the closing line); f720 (end card, every
         word inside the safe band). Every frame: nothing readable below y 1330.

VARIABLES (maxLength): time 8; q1, q2, q3 60; a1, a2, a3 140; rule1, rule2, rule3 32;
         closing 48; cta 40; url 32. The script writer (Phase 3, structured script) must keep
         to these limits; the compliance gate checks every value; captions repeat every word
         shown (the brand rule: no text in images that is not also in the caption).
