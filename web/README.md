# web：Labs-Lotto 網站（Cloudflare Pages）

Vue 3 + Vite + TypeScript + vue-router + Naive UI + vue-echarts，API 是 Pages Functions + Hono，只讀 D1。
契約：`../db/d1/0001_init.sql`（D1 schema）、`../db/d1/API.md`（API 格式）。

> 開獎為隨機，統計不能預測、也不能提高中獎機率。本站僅供個人研究，與台灣彩券無關。

## 安裝

需要 Node.js 24。

```bash
npm ci
```

esbuild、workerd 的 install script 已在 `package.json` 的 `allowScripts` 核准。

## 本機開發

```bash
npm run db:init:local     # 本機模擬 D1 建表（state 在 .wrangler/state）
npm run db:seed:local     # 匯入假資料（期別 999xxxxxx、報表 demo_local_seed）
npm run build             # vue-tsc 型別檢查 + vite build → dist/
npm run pages:dev         # http://127.0.0.1:8612：靜態檔 + /api（Functions + 本機 D1）
```

改前端時可以另開 `npm run dev`（http://127.0.0.1:5173，熱更新），`/api` 會轉給 8612，所以 `pages:dev` 要同時開著。

只綁 127.0.0.1。部署用 `wrangler pages deploy dist`（需要自己的 Cloudflare 帳號與 D1）。

## 結構

```
functions/api/[[route]].ts   Hono：全部 /api 路徑；export type AppType（前端 hc RPC 用）
functions/api/types.ts       回應型別（前後端共用）
src/
  layouts/AppLayout.vue      頁首導覽、主題切換、頁尾免責聲明
  pages/                     HomePage / HistoryPage / ReportsPage / ReportPage / NotFoundPage（只負責版面與取資料）
  components/                DrawBalls、DrawCard、PrizeTable、StateView、Disclaimer（外觀待定，可單獨替換）
  components/report/         ReportView（依 charts 陣列渲染）、ReportChart（vue-echarts）、DatasetTable、reportData.ts（資料轉換）
  composables/useTheme.ts    深色模式：跟隨系統 / 淺色 / 深色，Naive UI darkTheme 與 ECharts 'dark' 同步
  echarts.ts                 ECharts 按需註冊（新增圖表類型在這裡加），只有報表頁會載入
scripts/seed-local.sql       本機假資料
wrangler.toml                D1 binding DB → labs-lotto（database_id 換成自己的）
```

## 報表的資料流

API `GET /api/reports/:slug` 回傳 `charts[]` 與 `datasets{name: {columns, rows}}`。
`ReportView` 依序處理每個 chart：

- `type: 'table'` → `DatasetTable`（n-data-table，超過 20 列分頁）
- 其他 → `ReportChart`：`option.dataset = { source: [columns, ...rows] }`，series 用 `encode` 指欄名

視覺設計：風格 A「實驗室／數據儀表板」，規格見 `../docs/ui.md`；配色 token 在 `src/theme/tokens.ts`（Naive UI 與 ECharts 主題都從這裡來）。
