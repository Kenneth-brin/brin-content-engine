# Prompt: Build the Brin Product Knowledge Base

**How to run it:** Paste everything from `PROMPT START` to `PROMPT END` into the coding agent that works in the product's codebase. If Brin has more than one product, run it once in each product's repo.

**What you get:** one Markdown file, `docs/product-knowledge-base.md`, in the product repo. Copy it into the engine repo as `docs/product-knowledge-base.md` afterwards.

**Your part:** the code can't tell the agent everything, such as who the customers are or which claims marketing is allowed to make. The agent will ask you about those gaps. Answer what you can and say "skip" for the rest; skipped items stay in the file as TODOs.

---

## PROMPT START

Write a product knowledge base for this product, using this codebase as your main source, and save it as **one Markdown file** at `docs/product-knowledge-base.md`.

**Public website:** brinfrontdesk.com. Use this for the URL fields only; don't try to browse it.

### Why this exists

Brin is building a marketing engine that uses this file as its only source of truth about the product:

1. **Research agent.** Every day it searches the web for recent posts where people describe problems this product solves. It turns what it finds into market research and 5 content ideas.
2. **Content creation engine.** It turns the idea marketing picks into a video, image or reel in the product's brand.

So two things matter most:

- **Accuracy beats completeness.** Anything you write can end up in published marketing. A wrong claim is worse than a blank field. Describe only what the code shows or what I tell you.
- **Write pain points the way customers say them, not the way the code or marketing says them.** The research agent searches the web using your wording.

### Where to look

Work through the codebase before you write anything. Useful places:

- **What the product is and does:** README, `docs/`, changelog, package and app metadata
- **Customer-facing wording:** landing or marketing pages, onboarding flows, empty states, tooltips, emails, notification templates, i18n/translation strings
- **Features:** routes and pages, API endpoints, data models (what users create and manage), background jobs, integrations
- **What's actually shipped:** feature flags, plan gating, unfinished or hidden routes
- **Pricing and plans:** billing configuration, plan/tier definitions, plan limits
- **Brand:** design tokens, Tailwind/theme config, CSS variables, font imports, logo and image assets

### What you must not include

- Secrets, API keys, environment values, internal hostnames or admin URLs
- Customer names, user data or anything from seed/production data that identifies a real person or company
- Unreleased, flagged-off or half-built features presented as available. List them under **Upcoming** with their status instead.

### Process

1. **Explore** the codebase using the places above.
2. **Draft** the file using the template below. Keep the headings exactly as written, because the engine finds sections by heading.
3. **Ask me** about the gaps, at most 10 questions at a time. The code usually can't answer:
   - who the target customers are and what triggers them to buy
   - real customer quotes or results
   - competitors and the workarounds people use instead
   - claims marketing must not make
   - brand voice, if the UI copy doesn't make it clear
4. **Mark unknowns.** If something is still unknown after I answer, write `TODO: <the question you'd ask>` in its place. Do not guess.
5. **Run the checklist** at the end, then tell me how many TODOs are left and which sections you're least sure about.

### Writing rules

- **Tag every claim** about customers, results or the market:
  - `(confirmed)` when the code, the docs or I state it directly
  - `(inferred)` when it's your reasoning

  The engine never uses `(inferred)` items as public claims.
- **Pain point wording:**
  - Bad: "Lacks unified cross-channel performance visibility."
  - Good: "I post every day and have no idea which posts actually bring in leads."
- **Write benefits, not implementation.** Say "Get alerted the moment a payment fails", not "Webhook listener on `invoice.payment_failed`".
- **Search phrases and places are guesses.** You have no web access, so tag them `(inferred)`. The research agent will check them against real posts. Make them specific: "r/smallbusiness", not "forums"; questions or complaints a real person would type, not keywords.
- **Never invent** metrics, testimonials, customer names, pricing or integrations.

### Template

Fill in every section. Write `None` if a section genuinely doesn't apply, and `TODO: <question>` if it's unknown.

```markdown
# <Product Name>: Product Knowledge Base

_Last updated: YYYY-MM-DD · Source: codebase + interview with <name>_

## Overview
- **One-liner:** <what it does, plain language, under 20 words>
- **Description:** <2-4 sentences>
- **Category:** <e.g. scheduling software, CRM>
- **Status:** <live | beta>
- **URL:** <public product URL>

## Target Customers
### <Persona name>
- **Role / company type:**
- **Goals:**
- **Frustrations:**
- **Where they hang out online:** <specific communities, subreddits, platforms> (inferred)
- **Words they use:** <their jargon, not ours>
- **What triggers them to look for a solution:**

<repeat for each persona, 1-4 total>

## Pain Points
### PP-01: <pain in the customer's own words>
- **Who feels it:** <persona names>
- **How it shows up day to day:**
- **What it costs them:** <time, money, risk, stress>
- **How the product solves it:** <concrete; name the features>
- **Severity:** <high | medium | low>
- **Confidence:** <confirmed | inferred>
- **Search phrases:** (inferred)
  - "<something a real person would type or post>"
  - <5-10 total>
- **Where it gets discussed:** (inferred)
  - <specific communities, review sites, hashtags>

<repeat for 3-8 pain points; quality over quantity>

## Features
| Feature | What it does | Why the customer cares | Plan |
|---|---|---|---|
| | | | |

## Upcoming
| Feature | Status (flagged / in progress / planned) | Notes |
|---|---|---|
| | | |

## Integrations
- <only integrations that actually exist in the code>

## Pricing
| Plan | Price | What's included / limits |
|---|---|---|
| | | |

## Differentiators
- <why this product over alternatives; must be defensible from the code or confirmed by me>

## Alternatives
| Alternative | Type (competitor / workaround) | Where we win | Where we lose |
|---|---|---|---|
| | | | |

## Proof Points
| Claim | Source | Approved for public use? |
|---|---|---|
| | | |

## Objections
- **"<objection a skeptical buyer would raise>"**: <response>

## Content Angles
- <hooks or story ideas that fit this product>

## Brand
- **Voice:** <3-5 adjectives, plus do/don't notes based on the UI copy>
- **Example lines:** <3-5 real lines from the UI or marketing pages that sound like the product>
- **Banned words / phrases:**
- **Colors:** primary `#`, secondary `#`, accent `#`, background `#`, text `#`
- **Fonts:** heading `<font>`, body `<font>`
- **Logo files:** <paths in the repo; note light and dark versions>
- **Visual style notes:**

## Calls to Action
- **Primary CTA:**
- **Links:** <signup, pricing, demo, etc.>

## Do Not Say
- <claims we must not make: guarantees, unproven numbers, competitor attacks, etc.>

## Open TODOs
- <every remaining TODO, so a human can fill them in quickly>
```

### Final checklist (run before you summarize)

- [ ] All headings match the template exactly
- [ ] At least 3 pain points, each with search phrases and places where it gets discussed
- [ ] Every feature listed exists in the code and is shipped. Flagged or unfinished ones are under **Upcoming**
- [ ] No secrets, internal URLs, environment values or real customer data
- [ ] No invented metrics, testimonials or pricing
- [ ] Every claim about customers or the market is tagged `(confirmed)` or `(inferred)`
- [ ] Brand colors and fonts are taken from the actual theme/config files
- [ ] **Open TODOs** lists everything still unanswered

## PROMPT END
