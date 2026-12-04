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
| `strategies/` | One `.py` per strategy: picking strategies implement `pick()` (backtested automatically), free-form ones implement `build()`. See [strategies/README.md](strategies/README.md). Only some strategies are included here; the code behind the site's analysis reports (ML prediction, expected value, wheeling, the ranking, etc.) and the methods used by simulated picks is not published |
| `db/migrations/` | Postgres migrations |
| `db/d1/` | The D1 schema and the [site API contract](db/d1/API.md) |
| `web/` | The Vue site and Pages Functions. See [web/README.md](web/README.md) |
| `docs/` | [Architecture](docs/architecture.md), [game rules](docs/rules.md), [UI spec](docs/ui.md) (in Chinese) |

## Running locally

Requires Docker, [uv](https://docs.astral.sh/uv/) and Node.js 24.

```bash
# 1. Postgres (bound to 127.0.0.1)
echo "POSTGRES_PASSWORD=<choose one>" > db/.env && chmod 600 db/.env
docker compose -f db/compose.yml up -d

# 2. Pipeline: create tables, backfill draw history, try a strategy
cd pipeline
uv run lotto migrate
uv run lotto backfill                       # rate-limited backfill from the public data
uv run lotto status
uv run lotto lab list
uv run lotto lab run hot_numbers -g super638 # backtest only, nothing is published

# 3. Site (local simulated D1)
cd ../web
npm ci
npm run db:init:local && npm run db:seed:local
npm run build && npm run pages:dev          # http://127.0.0.1:8612
```

To load real data into the local D1: `uv run lotto sync --target local --full` and `uv run lotto publish <slug> --target local`. Deploying to Cloudflare requires your own account, a D1 database (set its id in `web/wrangler.toml`) and an API token.

## Tests

```bash
(cd pipeline && uv run pytest -q)   # uses a separate lotto_test database; DB tests are skipped without db/.env
(cd web && npx vue-tsc --noEmit -p tsconfig.app.json && npm run build)
(cd web && node --test)             # Access JWT verification
```

## Data source

Draw numbers and prizes come from Taiwan Lottery's publicly available draw results. This project is not affiliated with Taiwan Lottery Co., uses none of its trademarks or logos, and offers no proxy buying, pooled buying or betting of any kind.

## License

All rights reserved. The source is published for viewing and portfolio purposes only; any use requires prior written permission. See [LICENSE](LICENSE).
