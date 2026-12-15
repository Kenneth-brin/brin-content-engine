# Brin content engine

A Brin internal product for marketing **Brin Front Desk**. Every weekday it researches the problems med spas talk about
online, emails marketing 5 content ideas backed by that evidence, and makes the reel or image marketing picks. The
finished post goes to the separate social poster, where the founder approves it before anything is published. The
engine never publishes by itself.

**Status (2026-12-10):** built, tested and deployed on Railway with its jobs off. Being switched on step by step
([GO-LIVE.md](GO-LIVE.md)); next is real email and the daily jobs, then a week of test research before ideas go to
marketing.

## Where to start

| You want to | Read |
|---|---|
| Look after it day to day: what each email means, how to pause it, where the accounts are, how to change a key | [docs/RUNBOOK.md](docs/RUNBOOK.md) |
| Switch it on, step by step | [GO-LIVE.md](GO-LIVE.md) |
| Understand how it is built and where things are in the code | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Know why it works this way: decisions, budget, roadmap | [docs/PLAN.md](docs/PLAN.md) |
| Work on the code: the rules it keeps, how to run and test it, the build history | [HANDOFF.md](HANDOFF.md) |
| Check a product fact, brand rule or compliance rule | [docs/product-knowledge-base.md](docs/product-knowledge-base.md) |
| Make a new reel or template: the steps, timing, look, sound and checks | [docs/REEL-BLUEPRINT.md](docs/REEL-BLUEPRINT.md) |
| See every setting | [.env.example](.env.example) (names and defaults only) |

The founder and the person looking after it can also read the **Help** page in the dashboard.

## Running it on a laptop

```
py -3.11 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest                     # engine tests (Claude, Drive and email are stand-ins)
cd web && npm ci && npm run build                       # the dashboard
.venv/Scripts/python.exe -m pytest e2e --browser-channel msedge   # browser journeys through the dashboard
```

More, including running against a local Postgres and the dashboard in a browser, in [HANDOFF.md](HANDOFF.md).
