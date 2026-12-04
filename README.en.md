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
- **Reports refreshed after every draw.** After each draw the reports are re-run and published automatically; the site keeps only the latest version of each series.
- **Frozen reports.** Once published, a report never changes; the site only reads it and never recomputes.
- **Commit-reveal for simulated picks.** Before the draw only a hash of the picks is published; after the draw the numbers are revealed and anyone can check that nothing was changed after the fact.
- **Owner area.** Owner-only content is blocked on the server, not just hidden in the UI.
- **Resilient data flow.** Transient errors are retried automatically, and data is validated before it is written.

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
Public draw data
        │  fetched on a schedule
        ▼
Batch processing: clean data → backtest → build reports
        │  publish results
        ▼
Website: read-only, shows published reports
```

Reports are computed before they are published; the site only displays them.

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
| `docs/` | [Game rules](docs/rules.md), [UI spec](docs/ui.md) (in Chinese) |

## Data source

Draw numbers and prizes come from Taiwan Lottery's publicly available draw results. This project is not affiliated with Taiwan Lottery Co., uses none of its trademarks or logos, and offers no proxy buying, pooled buying or betting of any kind.

## License

All rights reserved. The source is published for viewing and portfolio purposes only; any use requires prior written permission. See [LICENSE](LICENSE).
