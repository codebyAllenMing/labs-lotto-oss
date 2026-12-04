// API 回應型別（契約：db/d1/API.md）。前端與 Functions 共用，不依賴 workers-types。
export const GAMES = ['super638', 'lotto649'] as const
export type GameCode = (typeof GAMES)[number]

export type Prize = {
  tier: number
  name: string
  /** 本期新提撥給這個獎項的金額（不含累積） */
  prize: number | null
  /** 上期滾入的累積獎金；本期彩池 = prize + last_prize（只有浮動獎項會累積，其他是 0）。
   *  D1 舊列在 sync --full 回填前沒有這個欄位，前端用 `== null` 判斷、退回只顯示 prize。 */
  last_prize: number | null
  winner_count: number | null
  per_prize: number | null
}

export type Draw = {
  game: GameCode
  period: number
  draw_date: string
  numbers: number[]
  extra: number
  appear_order: number[]
  sell_amount: number | null
  total_amount: number | null
  prizes: Prize[]
}

export type ReportMeta = {
  slug: string
  title: string
  game: string | null
  description: string | null
  kind: string | null
  params: Record<string, unknown>
  as_of_period: number | null
  published_at: string
}

/** 一張圖或表：dataset 指到 datasets 裡的資料表；type 'table' 用表格顯示，其餘用 option 畫 ECharts。 */
export type DataChart = {
  title: string
  dataset: string
  type?: 'table'
  option?: Record<string, unknown>
  /** 圖表高度（px）：桌面／手機（< 40rem）。沒填用預設 440／290。 */
  height?: number
  heightCompact?: number
}

/** 段落標題：在圖表之間插一個整列寬的小標題（例如「第一區（1–38 選 6）」），沒有資料表。 */
export type SectionChart = { type: 'section'; title: string }

export type Chart = DataChart | SectionChart

export const isSection = (c: Chart): c is SectionChart => c.type === 'section'

export type Dataset = { columns: string[]; rows: unknown[][] }

export type ReportDetail = ReportMeta & {
  charts: Chart[]
  datasets: Record<string, Dataset>
  /** 公開 API：被拿掉的站主專用資料表（D1 report_datasets.private = 1）有幾個；0 = 沒有。
   *  站主 API（/api/private/reports/:slug）一律是 0，因為什麼都沒拿掉。 */
  privateCount: number
}

export type DrawList = { total: number; items: Draw[] }

export type Status = { last_sync: unknown | null; last_update_status: unknown | null }

// ---------- 模擬選號（/api/sim）：沒有真的購買彩券，只記錄各方法的測試組合，開獎後對獎 ----------
export type SimOrderStatus = 'open' | 'settled' | 'cancelled'

export type SimTicket = {
  id: number
  order_id: number
  order_no: string
  status: SimOrderStatus      // 所屬注單的狀態
  method: string
  method_name: string
  ticket_no: number           // 注單內第幾注
  numbers: number[]
  extra: number | null        // 威力彩第二區；大樂透 null
  note: string | null
  created_at: string
  as_of_period: number
  target_period: number | null
  main_hits: number | null
  extra_hit: boolean | null   // 威力彩：第二區中；大樂透：特別號在這 6 個裡
  tier: number | null         // 0 = 沒中
  tier_name: string | null    // 獎項名稱（取自對獎那期的 prizes）；沒中是「沒中」
  prize: number | null
  expected_prize: number | null
  settled_at: string | null
}

export type SimOrder = {
  order_id: number
  order_no: string
  method: string
  method_name: string
  source: 'auto' | 'user'
  note: string | null
  as_of_period: number
  target_period: number | null
  tickets: number
  cost: number
  status: SimOrderStatus
  prize: number | null
  expected_prize: number | null
  created_at: string
  settled_at: string | null
  /** 這張注單的每一注（展開用）。 */
  items: SimTicket[]
}

export type SimMethodSummary = {
  method: string
  method_name: string
  tickets: number
  cost: number
  prize: number
  net: number
  return_pct: number | null   // 獎金 / 花費 × 100
  wins: number                // 有中獎（tier > 0）的注數
  expected_prize: number      // 已對獎各注的理論期望獎金合計
  by_tier: Record<string, number>   // 獎項名稱 → 注數
}

/** 累計損益：每個已對獎的期別一列；method 代碼 → 累計損益（元），expected → 理論期望（每注平均 × 5）。 */
export type SimCurvePoint = { period: number; draw_date: string; [method: string]: number | string }

export type SimHistoryDraw = { period: number; draw_date: string; numbers: number[]; extra: number; tickets: SimTicket[] }

/** 公開 /api/sim：待開獎那批只給「已產生」的承諾，不給號碼。 */
export type SimPending = {
  /** 這批注單要對的期別（下一期） */
  period: number
  /** 這批注單的截至期別 */
  as_of_period: number
  /** 產生時間（這批注單最早的 created_at，ISO 字串） */
  generatedAt: string
  /** 注數（只算自動產生的方法，不含站主自己的注單） */
  tickets: number
  /** 注單內容的 SHA-256（hex），開獎後可用公開的注單驗證；規格見 db/d1/API.md。 */
  hash?: string
}

export type SimOpen = { as_of_period: number; tickets: SimTicket[] }

type SimCommon = {
  game: GameCode
  cost_per_ticket: number
  methods: SimMethodSummary[]
  curve: SimCurvePoint[]
  history: SimHistoryDraw[]
  orders: SimOrder[]
}

/** 公開 GET /api/sim：沒有 open、沒有站主自己的注單（source = 'user'），orders 只有已對獎或已取消的。 */
export type SimResponse = SimCommon & { pending: SimPending | null; open?: undefined }

/** 站主 GET /api/private/sim：完整內容（含待開獎號碼與站主自己的注單），另附 pending 方便共用元件。 */
export type PrivateSimResponse = SimCommon & { pending: SimPending | null; open: SimOpen | null }

// ---------- 站主專區（/api/private/*，Cloudflare Access 驗證） ----------
/** GET /api/private/hidden：隱藏報表入口（/x/:key → 策略）。games 的第一個是預設彩種。 */
export type HiddenEntry = { key: string; strategy: string; games: GameCode[] }

/** GET /api/private/whoami */
export type WhoAmI = { email: string }
