# Labs-Lotto

[中文](README.md)

Draw data collection, statistical analysis and a report site for Taiwan's **Super Lotto 6/38** (威力彩) and **Lotto 6/49** (大樂透).

**Live site:** https://lotto.allenmingstudio.com (in Traditional Chinese)

> Lottery draws are random; statistics cannot predict winning numbers. This is a personal project with no affiliation with Taiwan Lottery Co. It offers no ticket purchasing or betting of any kind.

## Why

The lottery is an ideal statistics textbook: every draw is independent and the true probabilities are known in advance, so the ground truth is known. Whenever a method looks like it works, you can check against real data whether it is fooling you.

The project uses lottery data to practise statistics, data visualization and data engineering, and in particular to learn to recognise:

- **Overfitting**: a rule tuned to look great on history that fails as soon as it is validated forward;
- **Multiple testing**: try enough methods and a few will always look "significant";
- **Confounding**: the jackpot is won more often around Lunar New Year because more tickets are sold, not because of luck.

**This is not a number-picking tool.** Every method on the site is compared with random computer picks and with the theoretical probability, and the conclusion is almost always the same: no better than random.

## Highlights

- **Walk-forward validation.** Each picking method only sees data available at the time, then is scored against the next draw. 100 sets of random computer picks run alongside as a baseline, and profit/loss uses the actual prize payouts.
- **59 reports refreshed after every draw.** When a new draw arrives, the reports listed in `report_plan.toml` are re-run on the latest data and published; the site keeps only the latest version of each series.
- **Frozen reports.** Reports are computed in the pipeline and frozen once published; the site only reads them and never recomputes.
- **Commit-reveal for simulated picks.** Each method generates test picks every draw (nothing is actually bought). Before the draw, the public page shows only "N picks generated" plus a SHA-256 hash of their contents. After the draw the numbers are revealed and anyone can recompute the hash to confirm nothing was changed after the fact.
- **Public vs. private split.** Each method's output for the next draw and hidden reports are owner-only. Cloudflare Access protects those paths and the Functions verify the Access JWT themselves (RS256, JWKS, aud, iss, exp, email). Private data is stripped server-side, not just hidden in the UI.
- **Resilient pipeline.** Fetching backs off on 5xx/429. D1 uploads retry transient errors in rounds (3 tries → wait 1 minute → 3 tries → wait 1 minute → 3 tries), and re-sending a whole batch never duplicates rows. Data is validated before it is written (number ranges, duplicates, prize fields).

## Reports and strategies

The site's reports fall into two groups. "Code public" means its code is in this repo; the code for the rest is not published, but all results are on the site.

### Picking-method backtests (code public)

Every method is validated walk-forward: it only sees data available at the time, is scored against the next draw, and is compared with 100 sets of random computer picks and the theoretical probability, with profit/loss from the actual prizes.

| Method | How it picks |
|---|---|
| Hot numbers | Most frequent numbers in the last N draws (series for 10, 20, 30 and 100 draws) |
| Cold numbers | Numbers absent the longest |
| Hot/cold mix | 3 hot + 3 cold |
| Overdue ratio | Draws since last seen ÷ average gap, highest first |
| Momentum | Numbers whose rate over the last 10 draws rose most above the last 100 |
| Repeat last | Copy the previous draw |
| Balanced shape | Odd/even 3:3, low/high 3:3 |
| Centred sum | Sum of the six numbers within the middle 50% of history |
| Zone spread | Split numbers into six zones, one from each |
| No consecutive | No consecutive numbers, at most 2 sharing a last digit |
| Neighbours | Numbers next to last draw's numbers |
| Common pairs | Pairs drawn together most often |
| High unpopular | The longest-absent numbers from 32 up (many people pick birthdays, 1–31) |
| Fixed numbers | The same ticket every draw (control group) |

### Analyses

| Report | Code |
|---|---|
| Sum of numbers distribution | Public |
| Draw calendar and sales | Public |
| Gap between appearances (box plot) | Public |
| Recent frequency vs. next-draw probability | Not public |
| Number-pair heat map | Not public |
| Does "reading the road" work? (baccarat-style, Super Lotto only) | Not public |
| Next-draw prediction: machine learning vs. simple methods | Not public |
| Evolved picks: the better the past fit, the worse the future? (overfitting demo) | Not public |
| Randomness audit of the draws | Not public |
| What is one ticket worth? (jackpot vs. expected value) | Not public |
| Which numbers do people like? (inferred from winner counts) | Not public |
| Wheeling: what is guaranteed and what it costs | Not public |
| Picking-strategy ranking | Not public |

Every report is produced for both games, except road reading (Super Lotto only). How to write a strategy: [strategies/README.md](strategies/README.md).

## Architecture

```
Taiwan Lottery public draw data
        │  fetch (draw days only, rate-limited, with backoff)
        ▼
Home Mac mini (batch jobs only, no web server)
  ├─ Postgres: draws, prizes, report results, simulated picks (source of truth)
  └─ Python pipeline: fetch → validate → store → backtest → reports → notifications
        │  sync / publish (Cloudflare D1 HTTP API, outbound only)
        ▼
Cloudflare D1 (read-only replica)
        │
Pages Functions (Hono, read-only) ──▶ Vue 3 site (Cloudflare Pages)
        │
Cloudflare Access + JWT check: protects only the owner area (/me, /x, /api/private)
```

The site stays up when the home machine is off; the data simply stops at the last sync. The reasoning behind each choice is in [docs/architecture.md](docs/architecture.md) (in Chinese).

## Tech stack

| Layer | Tools |
|---|---|
| Pipeline | Python 3.12, uv, psycopg 3, pandas, NumPy, scikit-learn, Typer, httpx, pytest |
| Primary database | PostgreSQL 18 (Docker Compose) |
| Cloud | Cloudflare D1, Pages, Pages Functions (Hono), Access |
| Front end | Vue 3, Vite, TypeScript, vue-router, ECharts (vue-echarts), Naive UI, VueUse |

## Layout

| Path | Contents |
|---|---|
| `pipeline/` | The Python package and the `lotto` CLI: fetching, ingest, D1 sync, the report framework (`labs_lotto/lab/`), simulated picks, notifications, tests |
| `pipeline/report_plan.toml` | Reports regenerated after every draw |
| `pipeline/special_draws.toml` | Special draw dates, e.g. extra Lunar New Year draws |
| `strategies/` | One `.py` per strategy: picking strategies implement `pick()` (backtested automatically), free-form ones implement `build()`. See [strategies/README.md](strategies/README.md). Only some strategies are included; see "Reports and strategies" above |
| `db/migrations/` | Postgres migrations |
| `db/d1/` | The D1 schema and the [site API contract](db/d1/API.md) |
| `web/` | The Vue site and Pages Functions. See [web/README.md](web/README.md) |
| `docs/` | [Architecture](docs/architecture.md), [game rules](docs/rules.md), [UI spec](docs/ui.md) (in Chinese) |

## Data source

Draw numbers and prizes come from Taiwan Lottery's publicly available draw results. This project is not affiliated with Taiwan Lottery Co., uses none of its trademarks or logos, and offers no proxy buying, pooled buying or betting of any kind.

## License

All rights reserved. The source is published for viewing and portfolio purposes only; any use requires prior written permission. See [LICENSE](LICENSE).
