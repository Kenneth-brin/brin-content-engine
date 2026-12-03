# Brin Front Desk: Product Knowledge Base
_Last updated: 2026-12-03 · Source: codebase (main at 67434ea) + interview with Ramoel (questions skipped for now, so every gap stays a TODO)_

> Title uses a colon rather than the template's dash: the product's own house rule bans em dashes everywhere. Every `##` section heading is exactly as the template has it.
>
> **Read before using anything here in public:** published pages and posts must say **"virtual assistant"**, never "AI". See **Do Not Say**. Search phrases below may contain "AI" because that is how customers search; they are for research, not for copy.

## Overview
- **One-liner:** A virtual assistant that answers the calls your med spa cannot take, and only says what you approved.
- **Description:** Brin Front Desk picks up the calls a med spa's team cannot take (busy lines, after hours, weekends) on the practice's existing number via call forwarding. It answers only from information the practice approved, refuses every clinical question and hands it to the team, offers callers free appointment times for the practice to approve, and turns every call into a message with a name, a number and a transcript. The owner manages it from a web portal. (confirmed)
- **Category:** Virtual phone receptionist / call answering for med spas (aesthetic clinics)
- **Status:** live (pilot stage: the Terms say the line carries test traffic only until the Business Associate Agreements are signed; see Open TODOs)
- **URL:** https://brinfrontdesk.com

## Target Customers
### Single-location med spa owner
- **Role / company type:** Owner or owner-operator of one med spa location (injectables, facials, laser). The landing page names this exact profile: "A single-location med spa whose front desk is often with a client in the room." (confirmed)
- **Goals:** Stop losing new clients to unanswered calls; keep the front desk focused on the clients in the room; protect the practice from anything being said in its name that it did not approve. (inferred)
- **Frustrations:** Calls ring out while the team is with clients; voicemails nobody checks; worry that an automated line will give medical advice or make promises. (inferred, consistent with the product's "Safe by design" positioning, which leads with liability: confirmed as a design choice from a review on 27 October 2026)
- **Where they hang out online:** (inferred) American Med Spa Association (AmSpa) community and events, Facebook groups for med spa owners and aesthetic injectors, Instagram (#MedSpaOwner, #MedSpaBusiness, #AestheticsBusiness), r/MedSpa, r/smallbusiness, r/Esthetics, LinkedIn med spa and aesthetics business groups
- **Words they use:** "front desk", "missed calls", "voicemail", "new patient calls", "consults", "book a consult", "after hours", "injector", "provider", "Botox", "filler", "lip filler", "HydraFacial", "laser hair removal", "no-shows", "my receptionist", "answering service" (inferred)
- **What triggers them to look for a solution:** TODO: what actually made the pilot customers start looking (a receptionist quitting, opening later hours, a bad month of missed calls, running paid social ads)?

### Med spa practice manager / front desk lead
- **Role / company type:** The person who runs the phones and the schedule at a med spa. Portal accounts are all one type ("Business account"), so this person can log in alongside the owner. (confirmed for the product; inferred as a buyer persona)
- **Goals:** Get through the day's check-ins without the phone pulling them away; come in to a clean list of who called and what they need. (inferred)
- **Frustrations:** Juggling check-ins, payments and a ringing phone at the same time; callbacks with no name or reason; being blamed for missed calls. (inferred)
- **Where they hang out online:** (inferred) Facebook groups for med spa front desk and patient coordinators, r/Esthetics, r/receptionists, Instagram, TikTok (#frontdesklife, #medspalife)
- **Words they use:** "the phones", "callbacks", "patient coordinator", "I can't answer and check people in at the same time", "the voicemail box is full" (inferred)
- **What triggers them to look for a solution:** TODO: does the manager ever buy or recommend this, or only the owner?

## Pain Points
### PP-01: "The phone rings while I'm with a client and I can't pick up, so I lose the booking."
- **Who feels it:** Single-location med spa owner; practice manager / front desk lead
- **How it shows up day to day:** The only person at the desk is checking someone in, taking payment or helping in a room; the call rolls to voicemail; the caller rings the next med spa on their list. (inferred)
- **What it costs them:** New clients and consults lost to competitors; staff stress. (inferred; the product does not publish a figure, and the landing calculator only multiplies the owner's own numbers)
- **How the product solves it:** Busy, unanswered and after-hours calls are forwarded to Brin Front Desk from the practice's own phone company, so the caller is answered, asked what they need, and offered real free times; the team gets a message with the name, number and reason. (confirmed)
- **Severity:** high
- **Confidence:** inferred (the product is built around this; no customer quote yet)
- **Search phrases:** (inferred)
  - "med spa missing calls while with patients"
  - "how do you handle phones when your receptionist is busy med spa"
  - "losing bookings because nobody answers the phone"
  - "best answering service for med spa"
  - "virtual receptionist for med spa"
  - "AI receptionist med spa worth it"
  - "front desk can't answer phone and check in clients"
  - "missed calls costing my med spa"
- **Where it gets discussed:** (inferred)
  - r/MedSpa, r/smallbusiness, r/Esthetics
  - Facebook groups for med spa owners
  - AmSpa articles and forums
  - Capterra and G2 reviews of med spa software (Boulevard, Zenoti, Vagaro, PatientNow)

### PP-02: "I'm scared an AI answering my phone will give medical advice or say something we'd get sued for."
- **Who feels it:** Single-location med spa owner
- **How it shows up day to day:** The owner avoids automated answering altogether, or sticks with voicemail, because a caller might ask whether Botox is safe in pregnancy or what to do about swelling. (inferred)
- **What it costs them:** Liability and reputational risk if something wrong is said; the alternative is missed calls. (inferred)
- **How the product solves it:** Clinical questions (symptoms, side effects, aftercare, medication, dosing) are always refused and passed to the team, by checks in the code rather than instructions a caller could talk it out of. Possible emergencies get the practice's approved script and the caller is told to call 911. Answers a business writes that would give clinical advice are blocked from being spoken. (confirmed)
- **Severity:** high
- **Confidence:** inferred as a customer pain; confirmed that the product's own positioning leads with it ("liability is the objection a med spa raises first", design review of 27 October 2026)
- **Search phrases:** (inferred)
  - "is it safe to use an AI receptionist for a medical spa"
  - "AI receptionist HIPAA med spa"
  - "will an AI answering service give medical advice"
  - "med spa liability virtual receptionist"
  - "can AI answer patient questions legally"
  - "AI phone answering healthcare risks"
- **Where it gets discussed:** (inferred)
  - AmSpa legal and compliance content
  - r/MedSpa, r/nursing (aesthetic injectors), r/HealthcareAdministration
  - LinkedIn posts by med spa consultants and attorneys

### PP-03: "Our voicemail is full of messages with no name and no number, and we spend the morning calling people back blind."
- **Who feels it:** Practice manager / front desk lead; owner
- **How it shows up day to day:** Mornings start with a pile of voicemails, many with no clear callback number or reason, and half the callers have already booked elsewhere. (inferred)
- **What it costs them:** Staff time and lost conversions. (inferred)
- **How the product solves it:** Every call arrives as a ticket with the caller's name, number (taken from the line they called from), their question in their own words, a transcript and a next step: call back, approve a time, or pass to a person. (confirmed)
- **Severity:** medium
- **Confidence:** inferred
- **Search phrases:** (inferred)
  - "too many voicemails at my med spa"
  - "how to organize patient callbacks"
  - "answering service that sends transcripts"
  - "clients don't leave voicemails anymore"
  - "how do I follow up on missed calls"
- **Where it gets discussed:** (inferred)
  - r/smallbusiness, r/receptionists
  - Facebook groups for med spa and salon front desk staff

### PP-04: "People call after hours wanting to book and by morning they've gone somewhere else."
- **Who feels it:** Single-location med spa owner
- **How it shows up day to day:** Evening and weekend callers (often the ones who saw an ad) hit voicemail or a closed message. (inferred)
- **What it costs them:** New clients, and wasted ad spend driving calls nobody answers. (inferred)
- **How the product solves it:** The line answers after hours and on weekends, offers times that are genuinely free (checked against opening hours, existing appointments and Google Calendar or Outlook busy times), holds the chosen time, and the owner approves it in one click the next morning; the caller can be texted when it is confirmed. It never tells a caller they are booked before the practice approves. (confirmed)
- **Severity:** high
- **Confidence:** inferred
- **Search phrases:** (inferred)
  - "after hours answering service med spa"
  - "how to book appointments after hours without staff"
  - "24/7 receptionist for small clinic"
  - "people call at night to book appointments"
  - "lose leads from Facebook ads because nobody answers"
- **Where it gets discussed:** (inferred)
  - Facebook groups for med spa marketing
  - r/MedSpa, r/PPC, r/FacebookAds
  - AmSpa marketing content

### PP-05: "A receptionist costs too much, and an answering service doesn't know anything about our treatments."
- **Who feels it:** Single-location med spa owner
- **How it shows up day to day:** A generic answering service takes a message for every question, even "how much is Botox" or "do you do lip filler"; hiring another person is out of budget. (inferred)
- **What it costs them:** Either salary for extra cover, or callers who hang up without getting a basic answer. (inferred)
- **How the product solves it:** It answers questions the practice approved from its own hours, services, prices and policies, set up from a standard med spa question library, the practice's website or an uploaded price list. Plan is $79 a month at the introductory rate, month to month, no setup fee. (confirmed)
- **Severity:** medium
- **Confidence:** inferred
- **Search phrases:** (inferred)
  - "cheap receptionist alternative for med spa"
  - "answering service that knows my prices"
  - "virtual receptionist cost per month"
  - "Smith.ai alternative for med spa"
  - "how much does a med spa receptionist cost"
- **Where it gets discussed:** (inferred)
  - r/smallbusiness, r/Entrepreneur
  - Capterra, G2 and Trustpilot reviews of answering services
  - Facebook groups for med spa owners

## Features
| Feature | What it does | Why the customer cares | Plan |
|---|---|---|---|
| Answers forwarded calls | Busy, unanswered and after-hours calls on the practice's existing number are forwarded to its Brin number and answered | Keep your number; stop losing callers to voicemail | Introductory rate |
| Approved answers only | Answers come only from questions and answers the owner wrote or approved, built from a standard med spa library, the practice's website or an uploaded PDF | Nothing is said in your name that you did not sign off | Introductory rate |
| Clinical questions always refused | Symptoms, side effects, aftercare, medication and dosing questions are refused and passed to the team | No medical advice from your phone line, and a caller cannot talk it into giving any | Introductory rate |
| Emergency handling | Emergencies get the practice's approved emergency script, the caller is told to call 911, and the team is alerted | A frightened caller is pointed to help immediately | Introductory rate |
| Price and hours checks | It cannot quote a price the practice has not published or state an opening time it has not recorded | No invented prices or hours | Introductory rate |
| Says what it is | Every call opens by saying the caller is speaking with a virtual assistant and that the call is transcribed; this cannot be edited out | Honest with your callers | Introductory rate |
| Every call becomes a message | Each call is a ticket with the caller's name, the number they called from, their question in their own words, a transcript and a next step | Call people back with context, not blind | Introductory rate |
| Appointment requests with real free times | Offers times free by the practice's hours, its existing appointments and (if linked) Google Calendar or Outlook busy times; holds the chosen time; translates time zones for callers elsewhere | Callers book while they are keen; nothing is double booked | Introductory rate |
| One-click approval on a Calendar page | The owner approves or declines each request; approved bookings are added to the practice's linked calendar; the owner is emailed a link when a request is waiting | You stay in control of the schedule | Introductory rate |
| Caller confirmation texts | The caller can be texted when the practice approves, declines, moves or cancels, only with consent asked on the call and only to the number they called from | Callers hear back without staff making calls | Introductory rate. TODO: confirm texting is switched on in production |
| Returning callers can cancel or move | If the practice switches it on, a caller can cancel or ask to move an existing appointment by phone | Fewer calls for the desk to handle | Introductory rate (off by default) |
| Setup from your website or price list | Reads the practice's website or a PDF and drafts answers and business details for the owner to accept, edit or skip | Setup takes minutes rather than an afternoon of typing | Introductory rate |
| Questions callers asked that nobody answered | A list of questions the line could not answer, grouped, so the owner can write the answer once | The line gets better every week | Introductory rate |
| Choose what it asks callers | The owner picks which details to collect (from a safe list; nothing clinical or financial) | Collect what your team actually needs | Introductory rate |
| Choose who gets told | The owner picks situations (clinical question, asked for a person, booking, and so on) that alert the team by email | The right person hears about what matters | Introductory rate |
| Choose the phone voice | Five approved voices, described by how they sound | The line sounds like your practice | Introductory rate |
| Test your own line | A Tests page in the portal to talk to the line as a caller would, by voice or by typing | Hear exactly what callers will hear before going live | Introductory rate |
| Public demo | A browser demo and a demo phone number anyone can try without signing up | Hear it before you buy | Free |
| Calls list and minutes used | Calls list with outcomes and transcripts; minutes used against the allowance shown on the dashboard and plan page | See what the line did and what you are using | Introductory rate |
| Data export on request | Brin will send everything an account holds on request, and delete it | You are never locked in | Introductory rate |

## Upcoming
| Feature | Status (flagged / in progress / planned) | Notes |
|---|---|---|
| Multiple locations on one number | planned | Landing page: "Not yet for these. Some of this is coming." |
| Appointments confirmed on the call with no human approval | planned | Deliberately not built: the practice approves every appointment |
| Languages other than English | planned | Pilot is English only |
| CRM replacement / taking payments from callers | planned | Out of pilot scope |
| Transferring a live call to a person | planned | Not built; callers asking for a person get a message and an alert |
| Staff alerts by SMS or WhatsApp | planned | Team alerts are email only today |
| Industries other than med spas | in progress | The system is built to add an industry profile; no second industry exists yet |
| Emergency pause control | flagged | Built and withdrawn from the pilot (returns 404) |
| Pioneer Program (60-day free pass) | flagged | Invite only, five places, via promo code or link. See Pricing. TODO: may marketing mention it? |

## Integrations
- Your existing phone line (call forwarding from any phone company; the practice keeps its number)
- Google Calendar (Google Workspace accounts only; busy times only are read, and approved bookings are written back)
- Microsoft Outlook calendar (Microsoft 365 work accounts only; same as above)
- Text messages to callers (sent from one Brin Front Desk number)
- Email alerts to the practice's team
- Website import (reads the practice's public site)
- PDF import (price lists, question sheets)
- Card payments through Stripe checkout (for the subscription; no card fields in the product)

## Pricing
| Plan | Price | What's included / limits |
|---|---|---|
| Introductory rate | $79 / month while introductory places remain (first 50 paying businesses); price held for 12 months, then $99 | 200 call minutes a month (about 100 calls of 2 minutes), $0.25 a minute after that, one location, no setup fee, month to month, cancel any time; first payment refunded on request within 14 days; prices exclude applicable sales tax |
| Standard (after introductory places are gone) | $99 / month | Same plan. Shown only once the 50 introductory places are taken; never shown beside $79 |
| Pioneer pass (invite only) | Free for 60 days, no card, no automatic renewal | Five places, by Brin invitation and promo code. Not a public offer |

## Differentiators
- Clinical questions are refused by checks in the code, not by instructions, so a caller cannot talk it into giving medical advice. (confirmed)
- It speaks only answers the practice approved, and cannot quote an unpublished price or an unrecorded opening time. (confirmed)
- Every caller is told it is a virtual assistant and that the call is transcribed, and that wording cannot be removed. (confirmed)
- It offers genuinely free times from the practice's own calendar, and the practice approves every booking: it never tells a caller they are booked before that. (confirmed)
- Built specifically for med spas: setup starts from a med spa question library and a 34-item med spa service list. (confirmed)
- $79 a month, month to month, no setup fee. (confirmed) Lower than competitor quotes found in research (inferred; see Alternatives)
- Houston based. (confirmed: Brin Solutions' address is in Houston, Texas) TODO: is "Houston focus" a marketing angle you want?

## Alternatives
| Alternative | Type (competitor / workaround) | Where we win | Where we lose |
|---|---|---|---|
| Voicemail | workaround | Caller gets an answer and a free time now, team gets a structured message | Costs money; voicemail is free |
| Hiring another receptionist | workaround | A fraction of a salary; covers nights and weekends | A person can do clinical triage, payments and in-person work |
| Generic human answering service | competitor | Knows the practice's approved prices and services; offers real free times; costs less (inferred) | A human can handle unusual calls and live transfers |
| Smith.ai | competitor | Med spa specific, clinical refusal built in, lower monthly price (inferred) | TODO: confirm. Likely: larger company, human agents, more integrations (inferred) |
| Med spa software suites with phone tools (Boulevard, Zenoti, PatientNow, Podium) | competitor | Works alongside whatever system the practice uses; safety-first answering (inferred) | Bundled with booking and payments the practice may already pay for; real-time booking into their system (inferred) |
| Other virtual receptionists for med spas (Allo, Keragon, Frontdesk / myaifrontdesk) | competitor | Clinical refusals and approved-only answers are the product; a person approves bookings (inferred) | They advertise direct 24/7 booking and possibly more integrations (inferred) |

_Competitor rows come from `SOCIAL-CONTENT-PROPOSALS.md` web research of 3 December 2026 and are not verified._

## Proof Points
| Claim | Source | Approved for public use? |
|---|---|---|
| Clinical questions are always refused and passed to the team | Product behaviour, enforced in code and tested | Yes (it is on the live landing page) |
| Only says what the practice approved; never quotes an unpublished price | Product behaviour, enforced in code | Yes (live landing page) |
| Every caller is told it is a virtual assistant and that the call is transcribed | Product behaviour, enforced in code | Yes (live landing page) |
| Setup takes about five minutes | Landing page FAQ (Ramoel's figure) | Yes (live landing page) |
| 37% of calls to salons and spas go unanswered; 82% of those during business hours | Zenoti platform data, 2025 (vendor, salons and spas, not med spa only) | Only with the source named. TODO: confirm |
| 71% of salon and spa regulars have skipped booking because it was too hard to reach someone | Zenoti survey of 1,011 Americans, September 2025 (vendor) | Only with the source named. TODO: confirm |
| Customer results or testimonials | None exist yet | No |

## Objections
- **"What if it tells a patient something medical?"**: It cannot. Clinical questions are refused by checks in the code and passed to your team; possible emergencies are told to call 911 and your team is alerted.
- **"Callers hate talking to robots."**: It tells callers plainly what it is, answers the common questions in your own wording, and anything else becomes a message for your team. Try the demo line and judge the voice yourself.
- **"Will it double-book or promise appointments we can't keep?"**: It only offers times you are actually free, holds the chosen one, and never tells a caller they are booked until you approve it in one click.
- **"Do I have to change my phone number?"**: No. You forward the calls your team cannot take from your own phone company, and you can stop forwarding at any time.
- **"Setting it up sounds like a lot of work."**: About five minutes. It can read your website or a price list you upload, and starts from a standard med spa question library.
- **"What if it doesn't work for us?"**: Month to month with no contract, and your first payment is refunded on request within 14 days.
- **"Is it HIPAA compliant?"**: TODO: what is the approved answer? The Terms say the line carries test traffic only until the Business Associate Agreements are signed, and the landing page deliberately has no HIPAA question.

## Content Angles
- The 9 PM call: a caller asks a real question after hours and gets your own approved answer, then a time held for you to approve. (The landing page already shows this exchange.)
- "Three things it will not do, whoever asks": never gives clinical advice, only says what you approved, always says what it is.
- Show the refusal: someone asks "Is Botox safe while I'm pregnant?" and the line hands it to the team instead of improvising.
- The full-hands moment: the front desk checking a client in while the phone rings, and the call still gets answered.
- The Monday morning list: a page of messages with names, numbers and reasons instead of a voicemail box.
- "Put your own numbers in": missed calls a week times what a client is worth (the landing page calculator), always labelled as the size of the problem rather than a promise.
- Hear it before you decide: call the demo line.

## Brand
- **Voice:** plain, calm, honest, specific, reassuring without hype. Do: short declarative sentences, say exactly what it does and does not do, put the practice in control ("you approve"). Don't: hype, guarantees, revenue promises, "AI", em dashes, clinical-sounding claims.
- **Example lines:**
  - "Every missed call, answered. Only the way you approved."
  - "Three things it will not do, whoever asks."
  - "Leaves your team a message, not a voicemail."
  - "Callers pick a time you are free. You approve it in one click."
  - "Hear it answer before you decide."
- **Banned words / phrases:** "AI" (always "virtual assistant"), em dashes, "booked" / "confirmed" for an appointment the practice has not approved, "24/7 booking", "replaces your receptionist", "HIPAA compliant" (until approved; see Objections), any outcome or efficacy claim about a treatment, "guaranteed revenue"
- **Colors:** primary `#4356c9` (accent, light theme; buttons `#4f66d9`), secondary `#6078ea` (periwinkle), accent `#17ead9` (mint; brand gradient runs mint to periwinkle at 135deg, used on small elements only), background `#faf7f1` (warm paper; dark theme `#0a1220`), text `#1e1810` (dark theme `#f4f1ea`)
- **Fonts:** heading `Fraunces`, body `Geist` (labels and small caps in `Geist Mono`)
- **Logo files:** `Frontend/static/brand/lockup-frontdesk.png` (product lockup), `Frontend/static/brand/lockup.png` (Brin wordmark), `Frontend/static/brand/mark.png` (icon / favicon), `Frontend/static/brand/email-lockup.png` (email; never delete or rename). No separate dark-mode files: the "Front Desk" word beside the art is live text, coloured `#177087` on light backgrounds and the brand cyan on dark.
- **Visual style notes:** Warm, light ground rather than clinical white; real photography of med spa interiors and callers (oak, cream, marble), never stock "robot" imagery; generous spacing; pill-shaped buttons; the saturated mint-to-periwinkle gradient only on small marks, with large areas getting the same hues at 6 to 18 percent. Images never carry text that is not also said in copy. Dark theme is deep navy.

## Calls to Action
- **Primary CTA:** Try the live demo
- **Links:**
  - Demo: https://brinfrontdesk.com/demo
  - Signup: https://brinfrontdesk.com/signup?plan=founders
  - Pricing: https://brinfrontdesk.com/#pricing (full plan: https://brinfrontdesk.com/plans)
  - Film: https://brinfrontdesk.com/watch
  - Demo phone line: shown in the landing page hero. TODO: confirm the number to publish in content
  - Contact: https://brinsolutions.com/contact

## Do Not Say
- "AI" anywhere in published copy. Always "virtual assistant".
- That it books or confirms appointments by itself. It offers times and holds one; the practice approves.
- That it is HIPAA compliant, or that it is safe for real patient data today. TODO: approved wording.
- Any revenue, booking or missed-call result for Brin Front Desk. There are no customer results yet.
- Any testimonial, customer name or practice logo until a real pilot customer gives written permission.
- Any claim about what a treatment does or its results.
- That it gives medical advice, triages symptoms, or replaces a provider or the front desk ("It backs your front desk up; it does not replace it").
- Two prices side by side or a struck-through price; a count of introductory places remaining.
- That it handles multiple locations, other languages, payments or live transfers.
- Attacks on named competitors.
- Unlabelled third-party statistics (always name the source and that it is vendor data), and the "79% book elsewhere" figure, which could not be traced to a source.

## Open TODOs
- TODO: What triggered your pilot customers to look for a solution?
- TODO: Does a practice manager ever buy or recommend this, or only the owner?
- TODO: Any real customer quote or result we may use, with permission?
- TODO: Confirm the competitor list and where we win and lose against each (especially Smith.ai, Allo, Keragon, Frontdesk, Boulevard).
- TODO: Approved answer to "Is it HIPAA compliant?" and whether the Business Associate Agreements are now signed for live traffic.
- TODO: Is caller texting switched on in production?
- TODO: May marketing mention the Pioneer Program?
- TODO: Is Houston (or Texas) a deliberate marketing focus?
- TODO: Which demo phone number should content publish?
- TODO: May the Zenoti statistics be used in content, with the source named?
- TODO: Any further claims marketing must not make, or words to avoid, beyond the list in Do Not Say?
