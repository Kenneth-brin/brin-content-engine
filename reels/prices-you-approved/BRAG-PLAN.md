# Brag Plan: Only the prices you approved (reel template)

Made with `/brag --full`, adapted for a template (see `reels/fair-question/BRAG-PLAN.md`). The idea came from the
second round of reel ideas ("The price you published"); the product facts are in `engine/content/lines.py` (SAID
price_question, price_answer, answers_rule, unverified_price), each checked against the product source.

## What the product really does (and why the reel is built this way)
The line does not read a practice's approved price answer word for word: on the phone, the demo page and the backup
line the voice model puts it in its own words. What it cannot do is change a figure. Every dollar amount it says is
checked against the practice's approved answers and price list; a reply naming any other figure is cut off and a fixed
sentence is said instead. So the reel shows the owner's approved answer as the owner's (never as the line's words), the
product's own rule about it, and the fixed sentence the line falls back to.

## Hook
Frame 0: the hook in big serif type ("It never makes up a price.").

## Key moments
- "Answers your line can give" (the setup screen's own heading): the demo practice's approved price answer as a row,
  switched On. Under it, the product's rule in big type: "It may put an answer in its own words, and it is never
  allowed to change a price or a time in it."
- A plain framing line ("A figure you never approved is cut off. It says this instead:"), then the demo card with the
  line's fixed sentence: "I do not want to give you the wrong figure, so I would rather not quote that. Let me take
  your details and someone from the team will confirm the price with you directly."

## Outro
The end card.

## Tone and format
Polished; calm, plain, honest. Vertical 1080x1920, 30 fps, 26.0 s (the fixed sentence is 30 words and gets its 9.5 s).

## Audio
The series' piano bed; brag CC0: a soft drop as the answer row and the card land, a key press as the rule is written,
a soft drop on the end card.

## Variables (maxLength)
hook 48 (the writer's only field); price_q, price_a, rule, guard, unverified (code: the product's words and one plain
framing line); cta 40; url 32.
