# Product material for the next templates

The exact words and screens the new templates may show, taken from the product (`XR-Brin/Brin-Front-Desk`,
`origin/main` at `a58152f`, 2026-12-03, the commit the knowledge base was written from). Read 2026-12-15.

A template may show the product saying or doing only what is below. Anything marked **model-worded** varies by call:
a template cannot quote it as the product's words. When a line here goes into `engine/content/lines.py`, a test should
compare it with the product source (as the refusal lines already are).

Paths are in the product repo, under `Backend/brin_front_desk/` and `Frontend/`.

## 1. The opening of every call

Built only in `greeting.py` (`greeting_for`) and spoken word for word (`realtime/monitor.py` `_say_exactly`).

Fixed sentences the product adds when the practice's own greeting lacks them (`greeting.py:109-124`):

```
You are speaking with a virtual assistant.
This call is transcribed so we can take your message accurately.
```

- With recording switched on (off by default) the second is instead: "This call is recorded and transcribed so we can
  take your message accurately."
- They go after the practice's words, before a closing question such as "How may I help you?".
- Portal wording (`portal/_greeting_hint.html`): these sentences "cannot be removed. Every call is transcribed so the
  medical refusals can read it, and some states require the caller to be told."

What a caller to the demo practice hears (built from `seed.py:457-461` plus the added sentence; not one string in the
repo):

> Thank you for calling Lumière Med Spa, a demo account for Brin Front Desk. I'm the virtual assistant helping while the
> team is unavailable. This call is transcribed so we can take your message accurately. How may I help you?

The default greeting for a new practice (`seed.py:202-205`): "Thank you for calling {practice}. I'm the virtual assistant
helping while the team is unavailable. How may I help you?"

## 2. Texting

**Off by default.** Texting needs `BRIN_SMS_SENDING=1`, a hosting platform and a verified sender (`sms.py`
`texting_ready`). While it is off the line never asks and never promises a text. The knowledge base still lists "Is caller
texting switched on in production?" as a TODO, so **no template shows a text step until that is answered.**

When on, the consent question is fixed (`appointments.py:104-108`):

```
Can Brin Front Desk text you at this number about this appointment? We only text about this appointment, usually once
or twice. Message and data rates may apply, and you can reply STOP at any time.
```

The text sent on approval (`appointments.py:380-408`): "Brin Front Desk: your appointment with {practice} on {Fri 3 Oct at
2:00 PM} is confirmed. To change it, call {practice} on {number}. Reply STOP to opt out." (The word "confirmed" is right
here: the practice has approved it.)

## 3. Offering a time and holding it

On the live phone line the wording is **model-worded**, steered by tool results that always say "Never say it is booked
or confirmed." On the demo and the try-it page these sentences are **fixed**, composed by code:

- `demo_brain.py:623`: `That's held for you and sent to the team to confirm.`
- `scheduling.py:766-822`, with times filled in: `Yes, {time} {day} is free.` / `I have {t1, t2 or t3} {day}. Which would
  you like?` / `We're closed on {Weekday}, but I have {t1, t2 or t3} {day}. Which would you like?`
- `demo_brain.py:620`: `Can I take your name?`
- When texting is off, the script for surfaces without tools ends: "That's held for you and sent to the team to confirm,
  and they'll call you to confirm it." (`realtime/session.py:1140-1180`, a shape the model follows).

Rules: at most 3 times offered, every 30 minutes, 7 days ahead. A held time has **no expiry**: it is held until the owner
decides; after 48 hours the request is flagged "more than two days".

**For templates:** show the offer with the demo's fixed sentence shapes and end on `That's held for you and sent to the
team to confirm.` Label the scene "Demo line", as the existing reel does.

## 4. The Calendar page (approval)

`portal/calendar.html:154-263`. A request waiting for the owner:

- Brin mark, eyebrow **Waiting for you**, pill **Request** (accent tone: `#4356c9` on a light periwinkle wash, mono 10 px
  uppercase).
- Title: `{first name} · {service}`; under it `Asked for: {preferred}, or {alternate} · {phone}`.
- Held note: `They chose this time from what your line offered, and it is held for them until you decide.`
- Texting note (one of): `They agreed to a text about it.` / `They did not want texts, so call them once you decide.` /
  `They were not asked about texts, so call them once you decide.`
- Day, Time and Length fields, then the **Approve** button (primary, pill-shaped); **Decline** is a ghost button.
- After approving: `Approved and on your calendar.`
- Card style: 1 px `#4356c9` border, 8 px radius, background `#6078ea14`.
- Page summary: `{n} request(s) waiting for you`. Legend: "A caller is waiting for your answer", "Booked", "Your own
  appointment", "Busy in your synced calendar".

The owner's email: subject `{practice}: an appointment request is waiting`; first line `A caller asked for an appointment
on {Friday 9 October at 2:00 PM}. The time is held for them until you decide.`; button `Open your calendar to approve or
decline`.

## 5. What a call leaves the practice

There is no separate "message card". A call becomes a row in **Calls** (`portal/calls.html`) and its detail page:

- Row: time (`14:05`) and weekday; caller name (or `Unidentified caller`) with the number dimmed; under it the caller's
  intent; on the right the length and pills.
- Outcome labels (`models.py OUTCOMES`): `Lead captured`, `Appointment requested`, `Question answered`, `Passed to your
  team`, `Message taken`, `No details left`, `Call did not connect`.
- Filter chips: `All`, `Needs a callback`, `Captured`, `Passed to your team`.
- Detail page sections: `Captured details`, `Stored summary`, `Recommended next step`, `Transcript`. Transcript bubbles
  are labelled `Caller` and `Virtual Assistant`.
- Fixed next steps (`realtime/tools.py`, `realtime/records.py`): `Call the caller back. They asked for a person.` /
  `Call the caller back. A clinical or emergency question was refused and routed to the team.` / `Review the transcript
  and follow up if the caller expects a reply.` Other next steps are model-worded.

**Correction to the research report:** "Call back" and "Approve a time" are not UI labels (they appear only in landing
page copy). Templates show the outcome pills and the "Recommended next step" heading.

## 6. Questions nobody had an answer for

The **From your callers** tab on the Assistant page (`portal/assistant.html:505-620`):

- Eyebrow `From your callers`; heading `{n} thing(s) nobody had an answer for`.
- Lead: `Your line said it did not have these and took a message, which is the safe answer and not a useful one. Writing
  an answer here puts it in your library switched off, so nothing a caller said changes what your line says until you
  approve it.`
- Each row: the question; under it `asked {n} times · last {12 Dec}`; a box `What should it say when somebody asks
  this?`; the button **Save as a draft answer**, with `Goes in switched off until you approve it.`; and `We will never
  answer this`.
- On save the answer is **not live**: it waits for the owner's **Approve** on the Answers tab.

**Correction to the research report:** there is no "Add an answer" button, and the answer is not added at once. That is
the stronger story: even a caller's question cannot change what the line says until the owner approves an answer.

## 7. The demo practice

`seed.py seed_demo_tenant`: **Lumière Med Spa**, a demo account (Houston, Central time). Public number (713) 555-0180.

| Day | Hours |
|---|---|
| Monday, Tuesday, Wednesday, Friday | 10 AM to 6 PM |
| Thursday | 10 AM to 8 PM |
| Saturday | 10 AM to 4 PM |
| Sunday | Closed |

Approved hours answer: "We are open Monday to Friday ten to six, Thursdays until eight, and Saturdays ten to four. We are
closed Sundays."

Services: Consultation ($75, credited toward treatment within 30 days); Botox and neurotoxins ($14 per unit); Dermal
filler (from $650 per syringe); HydraFacial ($195 signature, $250 deluxe); Laser hair removal (from $90 per session);
Microneedling with PRP and Skin tightening (quoted after consultation).

The unknown-question reply (`assistant.py:1093-1096`): "I do not have that detail in front of me. I will note the question
and a member of the team will follow up." The demo fixtures' callers and numbers are fictional (555 numbers); a template
should still invent its own first names rather than reuse them.

## 8. Look

`Frontend/static/css/tokens.css`, light theme: ground `#faf7f1`, surfaces `#f3eee4` and `#ffffff`, lines `#ded5c2`, ink
`#1e1810` / `#443c32` / `#554c40`, accent `#4356c9` (buttons `#4f66d9`), mint `#17ead9`, gradient mint to periwinkle
`#6078ea` at 135deg, good `#14702f`, warn `#9c4708`, alarm `#b4231d`. Radii 6 to 16 px; buttons and pills fully round.
Fraunces for display, Geist for the interface, Geist Mono for pills and labels.

Labels differ by surface: the landing-page phone uses `Demo line`, `Caller` and `Brin` (the existing reel's look); the
demo page uses `You` and `Virtual Assistant`; the portal's transcripts use `Caller` and `Virtual Assistant`.

## What this changes per template

| Template | Can show | Cannot show yet |
|---|---|---|
| The first thing every caller hears | The two fixed sentences in section 1, and the demo greeting | The texting question (texting is off); any law or news peg (needs legal review) |
| The call you couldn't take | The three refusal lines, the unknown-question reply, a Calls row with an outcome pill, the fixed next steps | Model-worded answers |
| Monday morning | Calls rows with outcome pills, as in section 5 | Counts or totals (they read as results) |
| Held for your approval | The demo's offer shapes, the held sentence, the Calendar request card, Approve, "Approved and on your calendar." | A text to the caller, until texting is confirmed on |
| Questions nobody answered | Section 6 as it is, Save as a draft answer, switched off until approved | "Add an answer", or an answer going live at once |
| Coverage week | The demo practice's hours in section 7 | "24/7" |
| Fair question | Features facts only (no product screen needed) | Live transfer, quality claims about the voice |
