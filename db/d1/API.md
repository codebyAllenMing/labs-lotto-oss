# 網站 API 契約（Pages Functions + Hono，只讀 D1）

所有回應都是 JSON。錯誤：`{ "error": "訊息" }` + 對應 HTTP 狀態碼。

網站是公開的作品集（2026-12-02）。路由分兩層：
- **公開**（下表）：任何人都能讀。不含方法對下一期的輸出、隱藏報表、站主自己的模擬注單、還沒開獎的測試組合——這些在伺服器端就拿掉，不是只在畫面上藏。
- **站主專區** `/api/private/*`（見「站主專區」一節）：一律先過 `requireOwner`（`web/functions/api/_access.ts`）驗證 Cloudflare Access 的 JWT。

| 路徑 | 說明 | 回應 |
|---|---|---|
| `GET /api/latest` | 兩彩種最新一期 | `{ super638: Draw, lotto649: Draw }` |
| `GET /api/draws?game=&from=&to=&limit=&offset=` | 歷史開獎；from/to 為 YYYY-MM-DD；limit 預設 50、上限 500；新到舊 | `{ total, items: Draw[] }` |
| `GET /api/draws/:game/:period` | 單期 | `Draw` |
| `GET /api/reports?game=` | 報表列表（不含資料）；**不含隱藏報表**（`reports.hidden = 1`） | `ReportMeta[]`（新到舊依 published_at） |
| `GET /api/reports/:slug` | 單份報表。**隱藏報表 → 404**；站主專用的資料表（`report_datasets.private = 1`）、引用它們的 chart、因此變空的段落標題都拿掉，`privateCount`＝拿掉幾個資料表 | `ReportDetail`（見下方） |
| `GET /api/sim?game=&limit=&order_limit=` | 模擬選號（沒有真的購買彩券）公開版：待開獎那批只給承諾 `pending`（不給號碼）、各方法成績、累計損益、對獎紀錄、已對獎或已取消的注單；**不含站主自己的注單**。game 必填；limit＝對獎紀錄期數（預設 30）；order_limit＝注單張數（預設 50）；上限都是 500 | `SimResponse`（見下方） |
| `GET /api/status` | 同步狀態 | `{ last_sync: {...} \| null, last_update_status: {...} \| null }` |

舊的公開 `GET /api/hidden/:strategy` 已移除（2026-12-02），改成 `/api/private/hidden/:strategy`。

```ts
type Draw = {
  game: 'super638' | 'lotto649'; period: number; draw_date: string;
  numbers: number[];        // n1..n6
  extra: number; appear_order: number[];
  sell_amount: number | null; total_amount: number | null;
  prizes: { tier: number; name: string; prize: number | null; last_prize: number | null;
            winner_count: number | null; per_prize: number | null }[];
}
// prizes 欄位的意思（細節：Postgres prizes 表、台彩 API 的 prize / lastPrize / perPrize / winnerCount）：
//   prize       本期新提撥給這個獎項的金額（不含累積）。固定獎金的獎項 = 每注獎金 × 注數
//   last_prize  上期滾入的累積獎金（上期沒人中 → 上期的 prize + last_prize；有人中 → 0）。2026-11-30 新增，
//               D1 舊列要 `lotto sync --target remote --full` 才會補上，前端要容許欄位不存在
//   本期彩池    = prize + last_prize（開獎前說的「頭獎上看 X 億」）
//   實際發出    = per_prize × winner_count；頭獎有人中而彩池不到保底（威力彩 2 億、大樂透 1 億）時補足
// total_amount 是本期所有獎項彩池的合計（含累積），不是銷售額 × 總獎金率
type ReportMeta = { slug: string; title: string; game: string | null; description: string | null;
  kind: string | null; params: Record<string, unknown>; as_of_period: number | null; published_at: string }
type DataChart = { title: string; dataset: string; type?: 'table'; option?: Record<string, unknown>;
  height?: number; heightCompact?: number }   // 圖表高度（px）：桌面／手機，沒填用 440／290
type SectionChart = { type: 'section'; title: string }   // 段落標題：整列寬的小標題，沒有 dataset
type Chart = DataChart | SectionChart
type ReportDetail = ReportMeta & { charts: Chart[];
  datasets: { [name: string]: { columns: string[]; rows: any[][] } };
  privateCount: number }   // 公開 API 拿掉了幾個站主專用資料表（0 = 沒有）；站主 API 一律 0
```

前端畫圖：`option.dataset = { source: [columns, ...rows] }`（ECharts dataset 的第一列是欄名），
series 用 `encode` 指到欄名。`type: 'table'` 的 chart 用表格顯示。`type: 'section'` 只顯示標題（型別與 `isSection` 在 `web/functions/api/types.ts`）。
series 的 `itemStyle.color` 可以寫 `token:<名稱>`（例如 `token:accent`），前端換成主題色（`web/src/components/report/reportData.ts`）。

## 站主專用資料表（2026-12-02）

- 策略 `META["private_datasets"] = [...]` → Postgres `report.meta.private_datasets`（`db/migrations/006_report_private_datasets.sql`）→ `lotto publish` 寫 D1 `report_datasets.private`（1／0，`db/d1/0004_private.sql`）。D1 還沒有這個欄位時 publish 自動補上，並把已發布的舊資料表依名稱標好。
- 目前標成 private 的：`ml_predict` 的 `next_main`、`next_main_top`、`next_second`、`next_second_top`（第二區「下一期第一名」原本在 `score_second` 裡，2026-12-02 拆出來），`evolve_overfit` 的 `next_pick` 和 `best_rule`（規則權重加上公開的開獎資料就能重算出 next_pick）。
- 公開 `/api/reports/:slug` 在產生回應（和快取）之前就拿掉；站主 `/api/private/reports/:slug` 回完整內容。
- 保險：公開 API 另外依欄名拿掉 `ml_predict` 資料表裡的「下一期第一名」欄（還沒重新發布、仍把它放在 `score_second` 的舊報表也不會外流）。

## 隱藏報表

- 策略 `META` 寫 `"hidden": True` → pipeline 寫入 Postgres `report.meta.hidden`，`lotto publish` 寫入 D1 `reports.hidden`（1／0）。
  D1 還沒有這個欄位時，publish 會先查 `pragma_table_info('reports')`，沒有就自動執行 `db/d1/0003_report_hidden.sql`，遠端不用手動套用。
- `GET /api/reports` 排除 `hidden = 1`，所以報表清單、首頁、排行榜連結、報表頁的上一份／下一份都不會出現隱藏報表。
  D1 還沒有 hidden 欄位時（舊資料庫）回傳全部報表。
- 公開 `GET /api/reports/:slug` 對隱藏報表回 404（2026-12-02 起；之前知道 slug 就能開）。
- 入口只在站主專區：`GET /api/private/hidden` 列出代號對應，`GET /api/private/hidden/:strategy?game=` 取報表（見下節）。前端 `/x/:key`，網站上不放任何連結，頁面加 `<meta name="robots" content="noindex,nofollow">`。

## 站主專區 `/api/private/*`（2026-12-02）

全部先過 `requireOwner`（`web/functions/api/_access.ts`、`_jwt.ts`）：

- 讀 `Cf-Access-Jwt-Assertion` header（沒有就讀 `CF_Authorization` cookie），當 RS256 JWT 用 `https://${ACCESS_TEAM_DOMAIN}/cdn-cgi/access/certs` 的 JWKS 驗章（WebCrypto，JWKS 在記憶體快取 10 分鐘）。
- 檢查 `aud` 含 `ACCESS_AUD`、`iss === https://${ACCESS_TEAM_DOMAIN}`、`exp`／`nbf`、`email` 等於 `OWNER_EMAIL`（不分大小寫）。
- 環境變數 `ACCESS_TEAM_DOMAIN`、`ACCESS_AUD`、`OWNER_EMAIL` 設在 Pages 專案（不寫進 `wrangler.toml`）。少任何一個 → **503**（fail closed）。沒有 token 或驗不過 → 401；email 不對 → 403。
- 本機開發：`web/.dev.vars`（不進 git，範本 `web/.dev.vars.example`）設 `DEV_ACCESS_BYPASS=1`，而且 host 是 `127.0.0.1` 或 `localhost` 才放行。
- 測試：`cd web && node --test tests/access.test.mjs`（JWT 驗證）。
- 所有回應（含錯誤）`Cache-Control: private, no-store`。

| 路徑 | 說明 | 回應 |
|---|---|---|
| `GET /api/private/whoami` | 目前登入的站主 | `{ email }` |
| `GET /api/private/reports/:slug` | 完整報表：含站主專用資料表、也能開隱藏報表 | `ReportDetail`（`privateCount` = 0） |
| `GET /api/private/hidden` | 隱藏報表代號對應（取代原本前端的 `web/src/hidden.ts`，對應表只在 Functions 裡，不進公開 bundle） | `{ key: string; strategy: string; games: GameCode[] }[]`（games 第一個是預設彩種） |
| `GET /api/private/hidden/:strategy?game=` | 用 slug 前綴 `<strategy>_<s638\|l649>_<期別>` 找 `hidden = 1` 的報表，取 `as_of_period` 最大的一份。game 必填；strategy 只能是 `[a-z0-9_]{1,40}`；不是隱藏報表或找不到 → 404 | `ReportDetail` |
| `GET /api/private/sim?game=&limit=&order_limit=` | 模擬選號完整版：含待開獎號碼 `open`、站主自己的注單、待開獎注單 | `PrivateSimResponse` |

## 模擬選號 `GET /api/sim`

資料來源：D1 `sim_orders`、`sim_tickets`（`db/d1/0002_sim.sql`，由 `lotto sim sync` 寫入）。還沒同步過（沒有這兩張表）或沒有資料時回
`{ pending: null, methods: [], curve: [], history: [], orders: [] }`（站主版另有 `open: null`）。已取消（cancelled）的注單只出現在 `orders`，不算進成績、曲線、對獎紀錄，也不出現在 `open`。

公開版（`/api/sim`）和站主版（`/api/private/sim`）的差別：
- 公開版沒有 `open`，改給 `pending`：只說「下一期的 N 注已在某時產生」和雜湊，不給號碼。開獎、對獎後那批注單才出現在 `history`、`orders`。
- 公開版排除站主自己的注單（`source = 'user'`、method `user`）：不出現在 `methods`、`curve`、`history`、`orders`，也不算進 `pending`。
- 公開版的 `orders` 只有已對獎（settled）或已取消（cancelled）的注單。

```ts
type SimTicket = { id: number; order_id: number; order_no: string; status: 'open' | 'settled' | 'cancelled';  // status = 所屬注單的狀態
  method: string; method_name: string; ticket_no: number;          // ticket_no = 注單內第幾注
  numbers: number[]; extra: number | null;                         // extra：威力彩第二區；大樂透 null
  note: string | null; created_at: string; as_of_period: number;
  target_period: number | null; main_hits: number | null;
  extra_hit: boolean | null;          // 威力彩：第二區中；大樂透：特別號在這 6 個裡
  tier: number | null;                // 0 = 沒中
  tier_name: string | null;           // 取自對獎那期 draws.prizes 的獎項名稱；沒中是「沒中」；還沒對獎是 null
  prize: number | null; expected_prize: number | null; settled_at: string | null }
type SimOrder = { order_id: number; order_no: string; method: string; method_name: string; source: 'auto' | 'user';
  note: string | null; as_of_period: number; target_period: number | null; tickets: number; cost: number;
  status: 'open' | 'settled' | 'cancelled'; prize: number | null; expected_prize: number | null;
  created_at: string; settled_at: string | null;
  items: SimTicket[] }                // 這張注單的每一注（畫面展開用）
type SimMethodSummary = { method: string; method_name: string; tickets: number; cost: number;
  prize: number; net: number; return_pct: number | null;   // 獎金 ÷ 花費 × 100
  wins: number;                       // tier > 0 的注數
  expected_prize: number;             // 已對獎各注的 expected_prize 合計
  by_tier: Record<string, number> }   // 獎項名稱 → 注數（頭獎在前，「沒中」最後）
type SimPending = {                  // 待開獎承諾（公開）：只算自動產生的方法
  period: number;                     // 要對的期別：as_of_period + 1（跨年時新一年第 1 期期別會跳，這時不準，以 as_of_period 為準）
  as_of_period: number;               // 這批注單的截至期別
  generatedAt: string;                // 這批最早的 created_at（ISO）
  tickets: number;                    // 注數（例如 5 個方法 × 5 注 = 25）
  hash?: string }                     // SHA-256（hex），算法見下方「待開獎承諾」
type SimResponse = {                  // 公開 /api/sim
  game: 'super638' | 'lotto649'; cost_per_ticket: number;      // 威力彩 100、大樂透 50
  pending: SimPending | null;
  methods: SimMethodSummary[];        // 只算已對獎；順序固定 gbm, logreg, decay, hot, random, user（有才列；公開版沒有 user）
  curve: { period: number; draw_date: string; [method: string]: number | string }[];
    // 每個已對獎期別一列，舊到新；method 代碼 → 累計損益（元），某方法那期沒有注單就沿用上一期；
    // expected → 理論期望累計：Σ（那期每注平均 expected_prize − 每注金額）× 5
  history: { period: number; draw_date: string; numbers: number[]; extra: number; tickets: SimTicket[] }[];
    // 已對獎的期別，新到舊，最多 limit 期
  orders: SimOrder[];                 // 新到舊（同一期照方法順序），最多 order_limit 張，含已取消；公開版只有已對獎／已取消
}
type PrivateSimResponse = SimResponse & {   // 站主 /api/private/sim：另含站主自己的注單與待開獎注單
  open: { as_of_period: number; tickets: SimTicket[] } | null }  // 最新一批待開獎（as_of_period 最大的 open 注單）
```

### 待開獎承諾（`pending.hash`）

開獎前公開雜湊、開獎後公開注單，任何人都能驗證號碼不是開獎後才補的（`simCommitText`，`web/functions/api/[[route]].ts`）：

1. 取這批（`as_of_period` 相同）自動產生方法的每一注，不含站主自己的注單。
2. 依 `order_no`（一般 ASCII 字串比較）、再依 `ticket_no` 排序。
3. 每注一行：`<order_no>:<ticket_no>:<第一區號碼由小到大以逗號連接>:<第二區，大樂透為空字串>`，例如 `S115000095-GBM:1:3,7,12,20,31,38:5`。
4. 各行以 `\n` 連接（最後一行後面沒有換行），UTF-8 編碼後取 SHA-256，輸出小寫 hex。

開獎後這批注單出現在公開 `orders[].items`，照上面的規則重算就能比對。
