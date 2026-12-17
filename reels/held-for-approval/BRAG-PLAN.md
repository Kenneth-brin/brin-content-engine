# Brag Plan: Held for your approval (reel template)

Made with `/brag --full`, adapted for a template (see `reels/fair-question/BRAG-PLAN.md`). Research:
`docs/research/template-market-research.md`, template 5. Product words and screens:
`docs/research/product-material.md`, sections 3 and 4.

## The angle
Owner approval is the most distinctive thing the product does, and competitors never lead with it. A caller asks for a
time, the demo line offers real free times, holds the one they pick, and nothing is booked until the owner presses
Approve. It answers the booking fear (double-booking, "it booked someone I can't see") without ever saying "24/7
booking".

## Hook (first 2 seconds)
Frame 0: the hook in big serif type ("Callers pick a time. You approve it.").

## Key moments
- The demo card: the caller asks for a time in their own words (it must trip none of the refusal gates); the line
  answers in the demo's own offer shape, built by code from the writer's three times and day ("I have 10:30 AM,
  11:00 AM or 11:30 AM on Saturday 19 December. Which would you like?"); the caller takes the first ("10:30 AM works for
  me."); the line says its fixed sentence, "That's held for you and sent to the team to confirm." The thread scrolls
  like a real chat between the two exchanges. A short line is written under the card ("Held, not booked.").
- The Calendar page: the request card as the portal draws it (Brin mark, "Waiting for you", the "Request" pill, the
  caller's first name and service, "Asked for:" with the held time, and the product's held note), then the Approve
  button is pressed and becomes the product's "Approved and on your calendar." The closing line is written under it.

## What is left out, and why
- No text to the caller: texting is off by default and unconfirmed for production.
- The card's texting note, Day, Time and Length fields and the Decline button are left out to keep the card readable.
- "Asked for:" shows the held time in the form the owner's email uses ("Saturday 19 December at 10:30 AM"); the exact
  form of that row's text on the Calendar page was not checked.

## Tone and format
Polished; calm, plain, honest. Vertical 1080x1920, 30 fps. Duration 27.6 s: the offer (about 20 words) and the held
note (19 words) need their reading time.

## Audio
The series' piano bed (0.7, fading out); brag CC0: soft drops as the card and the request card land, a key press as
the line under the card is written, one click as Approve is pressed, a soft drop on the end card.

## Storyboard
1. Hook, 2.7 s.
2. The call, 12.8 s: card grows in; ask; offer; scroll; reply; held; the line under the card.
3. The Calendar, 8.5 s: card lifts out; "Calendar"; the request card; Approve pressed; "Approved and on your
   calendar."; the closing line.
4. End card, 3.1 s.

## Variables (maxLength)
hook 48; ask 60 (no refusal gate); t1, t2, t3 (hidden choices: half-hour times 10:00 AM to 3:00 PM, which fit every open
day of the demo practice with its 60-minute default appointment); offer_day (hidden: Monday to Saturday);
offer_date 12 (hidden: "19 December"; must be a real date for that weekday); offer, reply, card_title and asked (code:
built from the shapes); held, held_note, approved (code: the product's words); caller_name 20 (hidden: a made-up first
name); service (hidden: one of the demo practice's services); beat 32; closing 40; cta 40; url 32.
