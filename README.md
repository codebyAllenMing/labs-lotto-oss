# Labs-Lotto

[English](README.en.md)

台灣**威力彩**（6/38）與**大樂透**（6/49）的開獎資料收集、統計分析與報表網站。

**網站：** https://lotto.allenmingstudio.com

> 開獎為隨機，統計不能預測中獎。本站是個人作品，與台灣彩券沒有任何關係，不提供任何購買或投注服務。

## 為什麼做這個

彩券是很好的統計教材：每期獨立、每個號碼的機率事先就知道，「正確答案」是已知的。所以任何方法看起來有效時，都可以拿真實資料驗證它是不是在騙自己。

這個專案用彩券練習統計、資料視覺化和資料工程，重點是學會辨認：

- **過度擬合**：在歷史資料上調出漂亮的規則，往後一驗證就失靈；
- **多重比較**：試的方法夠多，總有幾個「看起來顯著」；
- **混淆因子**：例如春節頭獎比較常有人中，是因為賣得多，不是運氣好。

**這不是選號工具。** 網站上每個方法都和「電腦隨機亂選」、「理論機率」放在一起比，結論幾乎都是：沒有比亂選好。

## 重點

- **往前驗證（walk-forward）**：每個選號方法只用「當時已知」的資料選號，再對下一期開獎；同時跑 100 組電腦隨機選號當基準，並用實際獎金算損益。
- **59 份報表每期自動更新**：抓到新一期之後，`report_plan.toml` 列出的報表用最新資料重跑、發布，網站上每個系列只留最新一版。
- **報表凍結**：報表在 pipeline 端算好、發布後就不再改；網站只讀、不重算。
- **模擬選號的承諾機制（commit-reveal）**：各方法每期產生測試組合（沒有真的購買）。開獎前，公開頁只顯示「已產生 N 注」和組合內容的 SHA-256；開獎後公開號碼，任何人都能重算雜湊比對，證明號碼沒有事後修改。
- **公開與站主專區分離**：方法對下一期的輸出、隱藏報表等只給站主。由 Cloudflare Access 保護路徑，Functions 再自己驗一次 Access JWT（RS256、JWKS、aud、iss、exp、email），私有資料在伺服器端就拿掉，不只是畫面上藏起來。
- **可靠的 pipeline**：抓取遇到 5xx／429 退避重試；上傳 D1 遇到暫時性錯誤時分輪重試（3 次 → 等 1 分鐘 → 3 次 → 等 1 分鐘 → 3 次），整批重送也不會重複寫入。資料寫入前會做完整性檢查（號碼範圍、重複、獎項欄位）。

## 架構

```
台灣彩券公開開獎資料
        │  抓取（只在開獎日、限速、退避重試）
        ▼
家裡的 Mac mini（批次執行，不跑網頁伺服器）
  ├─ Postgres：開獎、獎金、報表結果、模擬選號（主資料）
  └─ Python pipeline：抓取 → 檢查 → 寫入 → 策略回測 → 報表 → 推播
        │  同步／發布（Cloudflare D1 HTTP API，只往外連）
        ▼
Cloudflare D1（唯讀副本）
        │
Pages Functions（Hono，只讀）──▶ Vue 3 網站（Cloudflare Pages）
        │
Cloudflare Access ＋ JWT 驗證：只保護站主專區（/me、/x、/api/private）
```

主機關機時網站照常運作，資料停在最後一次同步。設計理由見 [docs/architecture.md](docs/architecture.md)。

## 技術

| 層 | 使用 |
|---|---|
| Pipeline | Python 3.12、uv、psycopg 3、pandas、NumPy、scikit-learn、Typer、httpx、pytest |
| 主資料庫 | PostgreSQL 18（Docker Compose） |
| 雲端 | Cloudflare D1、Pages、Pages Functions（Hono）、Access |
| 前端 | Vue 3、Vite、TypeScript、vue-router、ECharts（vue-echarts）、Naive UI、VueUse |

## 目錄

| 路徑 | 內容 |
|---|---|
| `pipeline/` | Python 套件與 `lotto` CLI：抓取、寫入、D1 同步、報表框架（`labs_lotto/lab/`）、模擬選號、推播、測試 |
| `pipeline/report_plan.toml` | 每期自動重做的報表清單 |
| `pipeline/special_draws.toml` | 特殊開獎日（例如大樂透春節加開） |
| `strategies/` | 一個策略一個 `.py`：選號型寫 `pick()`（自動回測），自由型寫 `build()`。見 [strategies/README.md](strategies/README.md)。公開版只收錄部分策略；網站上的分析類報表（機器學習預測、期望值、包牌、排行榜等）和模擬選號用到的方法，程式碼不公開 |
| `db/migrations/` | Postgres migration |
| `db/d1/` | D1 schema 與 [網站 API 契約](db/d1/API.md) |
| `web/` | Vue 網站與 Pages Functions，見 [web/README.md](web/README.md) |
| `docs/` | [架構](docs/architecture.md)、[彩種規則](docs/rules.md)、[畫面規格](docs/ui.md) |

## 在本機執行

需要 Docker、[uv](https://docs.astral.sh/uv/)、Node.js 24。

```bash
# 1. Postgres（只綁 127.0.0.1）
echo "POSTGRES_PASSWORD=<自己設一個>" > db/.env && chmod 600 db/.env
docker compose -f db/compose.yml up -d

# 2. Pipeline：建表、回補歷史開獎資料、試跑一個策略
cd pipeline
uv run lotto migrate
uv run lotto backfill                       # 從公開資料回補，請求之間有限速
uv run lotto status
uv run lotto lab list
uv run lotto lab run hot_numbers -g super638 # 回測，不發布

# 3. 網站（本機模擬 D1）
cd ../web
npm ci
npm run db:init:local && npm run db:seed:local
npm run build && npm run pages:dev          # http://127.0.0.1:8612
```

要把真的資料送到本機 D1：`uv run lotto sync --target local --full`、`uv run lotto publish <slug> --target local`。部署到自己的 Cloudflare 需要自己的帳號、D1（填進 `web/wrangler.toml`）與 API token。

## 測試

```bash
(cd pipeline && uv run pytest -q)   # 用獨立的 lotto_test 資料庫；沒有 db/.env 時略過需要資料庫的測試
(cd web && npx vue-tsc --noEmit -p tsconfig.app.json && npm run build)
(cd web && node --test)             # Access JWT 驗證
```

## 資料來源

開獎號碼與獎金來自台灣彩券公開的開獎資料。本專案與台灣彩券沒有任何關係，不使用其商標或 Logo，也不提供代買、合買或任何投注。

## 授權

保留一切權利（All rights reserved）。原始碼公開僅供瀏覽與作品展示，任何使用都需要事先取得書面同意，詳見 [LICENSE](LICENSE)。
