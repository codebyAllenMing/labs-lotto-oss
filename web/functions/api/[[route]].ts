// Pages Functions：/api/*，只讀 D1（契約：db/d1/API.md）
import { Hono, type Context } from 'hono'
import { handle } from 'hono/cloudflare-pages'
import {
  GAMES, isSection, type Chart, type Draw, type DrawList, type Dataset, type GameCode, type HiddenEntry, type Prize, type PrivateSimResponse,
  type ReportDetail, type ReportMeta, type SimCurvePoint, type SimHistoryDraw, type SimMethodSummary, type SimOrder,
  type SimOrderStatus, type SimPending, type SimResponse, type SimTicket, type Status, type WhoAmI,
} from './types'
import { requireOwner, type AccessBindings, type AccessVariables } from './_access'

type Env = { Bindings: { DB: D1Database } & AccessBindings; Variables: AccessVariables }

/** 隱藏報表入口：/x/:key → 策略（只由 /api/private/hidden 提供，不放進前端 bundle）。games 的第一個是預設彩種。
 *  報表要隱藏：策略的 META 寫 "hidden": True（pipeline 會把 D1 reports.hidden 設成 1）。 */
// 公開版留空：站主在私人部署自行設定，例如 { key: '<代號>', strategy: '<策略名稱>', games: ['lotto649', 'super638'] }。
const HIDDEN_REPORTS: HiddenEntry[] = []

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/
const MAX_LIMIT = 500

function isGame(v: string | undefined): v is GameCode {
  return v !== undefined && (GAMES as readonly string[]).includes(v)
}

function isDate(v: string): boolean {
  if (!DATE_RE.test(v)) return false
  const d = new Date(`${v}T00:00:00Z`)
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v
}

function parseJson<T>(s: unknown, fallback: T): T {
  if (typeof s !== 'string') return fallback
  try {
    return JSON.parse(s) as T
  } catch {
    return fallback
  }
}

type DrawRow = {
  game: GameCode; period: number; draw_date: string
  n1: number; n2: number; n3: number; n4: number; n5: number; n6: number
  extra: number; appear_order: string; sell_amount: number | null; total_amount: number | null; prizes: string
}

function toDraw(r: DrawRow): Draw {
  return {
    game: r.game,
    period: r.period,
    draw_date: r.draw_date,
    numbers: [r.n1, r.n2, r.n3, r.n4, r.n5, r.n6],
    extra: r.extra,
    appear_order: parseJson<number[]>(r.appear_order, []),
    sell_amount: r.sell_amount,
    total_amount: r.total_amount,
    prizes: parseJson(r.prizes, []),
  }
}

type ReportRow = {
  slug: string; title: string; game: string | null; description: string | null; kind: string | null
  params: string; as_of_period: number | null; charts?: string; published_at: string
}

function toMeta(r: ReportRow): ReportMeta {
  return {
    slug: r.slug, title: r.title, game: r.game, description: r.description, kind: r.kind,
    params: parseJson<Record<string, unknown>>(r.params, {}), as_of_period: r.as_of_period, published_at: r.published_at,
  }
}

const DRAW_COLS =
  'game, period, draw_date, n1, n2, n3, n4, n5, n6, extra, appear_order, sell_amount, total_amount, prizes'
const META_COLS = 'slug, title, game, description, kind, params, as_of_period, published_at'
const SLUG_RE = /^[a-z0-9_]{1,64}$/
/** slug 裡的彩種代碼（pipeline/labs_lotto/lab/store.py 的 make_slug）。 */
const GAME_SHORT: Record<GameCode, string> = { super638: 's638', lotto649: 'l649' }
const isNoHiddenColumn = (err: unknown) => /no such column:?\s*hidden/i.test(String(err))
const isNoPrivateColumn = (err: unknown) => /no such column:?\s*private/i.test(String(err))

/** 站主專用資料表的備援規則（和 db/d1/0004_private.sql 的 UPDATE 相同）：D1 還沒有 private 欄位、
 *  或舊報表發布時還沒標記，也不會從公開 API 漏出去。 */
function isPrivateByName(slug: string, name: string): boolean {
  if (slug.startsWith('ml_predict_')) return ['next_main', 'next_main_top', 'next_second', 'next_second_top'].includes(name)
  if (slug.startsWith('evolve_overfit_')) return name === 'next_pick' || name === 'best_rule'   // 規則權重＋開獎資料可重算 next_pick
  return false
}

/** 舊版 ml_predict 把「下一期第一名」放在 score_second 裡（之後移到 next_second_top）。
 *  公開 API 一律拿掉這種欄位，D1 裡還是舊版報表時也不會漏出去。圖表用欄位名稱 encode，拿掉一欄不影響。 */
const PRIVATE_COLUMNS = new Set(['下一期第一名'])

function stripPrivateColumns(slug: string, d: Dataset): Dataset {
  if (!slug.startsWith('ml_predict_')) return d
  const drop = d.columns.map((c, i) => (PRIVATE_COLUMNS.has(c) ? i : -1)).filter((i) => i >= 0)
  if (!drop.length) return d
  const keep = (_: unknown, i: number) => !drop.includes(i)
  return { columns: d.columns.filter(keep), rows: d.rows.map((r) => (Array.isArray(r) ? r.filter(keep) : r)) }
}

/** 去掉引用已移除資料表的圖表，再去掉變空的段落標題（後面直到下一個段落都沒有圖表）。 */
function dropCharts(charts: Chart[], keep: (dataset: string) => boolean): Chart[] {
  const kept = charts.filter((c) => isSection(c) || keep(c.dataset))
  return kept.filter((c, i) => !isSection(c) || (i + 1 < kept.length && !isSection(kept[i + 1])))
}

/** 報表內容。includePrivate = false（公開 API）時拿掉 private = 1 的資料表與相關圖表，privateCount = 拿掉幾個。 */
async function reportDetail(db: D1Database, r: ReportRow, includePrivate: boolean): Promise<ReportDetail> {
  type Row = { name: string; columns: string; rows: string; private?: number | null }
  let results: Row[]
  try {
    results = (await db.prepare('SELECT name, columns, rows, private FROM report_datasets WHERE slug = ?').bind(r.slug).all<Row>()).results
  } catch (err) {
    if (!isNoPrivateColumn(err)) throw err
    results = (await db.prepare('SELECT name, columns, rows FROM report_datasets WHERE slug = ?').bind(r.slug).all<Row>()).results
  }
  const datasets: ReportDetail['datasets'] = {}
  const removed = new Set<string>()
  for (const d of results) {
    if (!includePrivate && (Number(d.private ?? 0) !== 0 || isPrivateByName(r.slug, d.name))) {
      removed.add(d.name)
      continue
    }
    const ds: Dataset = { columns: parseJson(d.columns, []), rows: parseJson(d.rows, []) }
    datasets[d.name] = includePrivate ? ds : stripPrivateColumns(r.slug, ds)
  }
  let charts = parseJson<Chart[]>(r.charts, [])
  if (removed.size) charts = dropCharts(charts, (name) => !removed.has(name))
  return { ...toMeta(r), charts, datasets, privateCount: removed.size }
}

// ---------- 模擬選號 ----------
/** 每注金額（元），和 pipeline/labs_lotto/sim.py 的 COST 一致。 */
const SIM_COST: Record<GameCode, number> = { super638: 100, lotto649: 50 }
/** 方法的固定顯示順序；沒列到的排在後面。 */
const SIM_METHOD_ORDER = ['gbm', 'logreg', 'decay', 'hot', 'random', 'user']
const SIM_TICKETS_PER_METHOD = 5
const methodRank = (m: string) => {
  const i = SIM_METHOD_ORDER.indexOf(m)
  return i < 0 ? SIM_METHOD_ORDER.length : i
}

type SimTicketRow = {
  id: number; order_id: number; order_no: string; status: SimOrderStatus; method: string; method_name: string
  ticket_no: number; numbers: string; extra: number | null; note: string | null; created_at: string; as_of_period: number
  target_period: number | null; main_hits: number | null; extra_hit: number | null; tier: number | null
  prize: number | null; expected_prize: number | null; settled_at: string | null
}
type SimOrderRow = {
  id: number; order_no: string; method: string; method_name: string; source: 'auto' | 'user'; note: string | null
  as_of_period: number; target_period: number | null; tickets: number; cost: number; status: SimOrderStatus
  prize: number | null; expected_prize: number | null; created_at: string; settled_at: string | null
}

const SIM_TICKET_COLS =
  't.id, t.order_id, o.order_no, o.status, t.method, t.method_name, t.ticket_no, t.numbers, t.extra, t.note, t.created_at, ' +
  't.as_of_period, t.target_period, t.main_hits, t.extra_hit, t.tier, t.prize, t.expected_prize, t.settled_at'
const SIM_TICKET_FROM = 'sim_tickets t JOIN sim_orders o ON o.id = t.order_id'
const SIM_TICKET_ORDER = 'ORDER BY t.as_of_period DESC, o.id, t.ticket_no'

function tierNameOf(tier: number | null, names: Map<number, string> | undefined): string | null {
  if (tier === null) return null
  if (tier === 0) return '沒中'
  return names?.get(tier) ?? `第 ${tier} 獎`
}

function toSimTicket(r: SimTicketRow, tierNames: Map<number, Map<number, string>>): SimTicket {
  return {
    id: r.id, order_id: r.order_id, order_no: r.order_no, status: r.status, method: r.method, method_name: r.method_name,
    ticket_no: r.ticket_no, numbers: parseJson<number[]>(r.numbers, []), extra: r.extra, note: r.note, created_at: r.created_at,
    as_of_period: r.as_of_period, target_period: r.target_period, main_hits: r.main_hits,
    extra_hit: r.extra_hit === null ? null : !!r.extra_hit, tier: r.tier,
    tier_name: tierNameOf(r.tier, r.target_period === null ? undefined : tierNames.get(r.target_period)),
    prize: r.prize, expected_prize: r.expected_prize, settled_at: r.settled_at,
  }
}

const sortTickets = (ts: SimTicket[]) =>
  ts.sort((a, b) => methodRank(a.method) - methodRank(b.method) || a.order_id - b.order_id || a.ticket_no - b.ticket_no)

function emptySim(game: GameCode): PrivateSimResponse {
  return { game, cost_per_ticket: SIM_COST[game], pending: null, open: null, methods: [], curve: [], history: [], orders: [] }
}

/** 公開回應：拿掉 open（待開獎號碼）。站主自己的注單在 buildSim(full = false) 時已經沒查出來。 */
function publicSim(r: PrivateSimResponse): SimResponse {
  const { open: _open, ...rest } = r
  return rest
}

async function sha256Hex(text: string): Promise<string> {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

/** 待開獎承諾的雜湊內容（規格見 db/d1/API.md「待開獎承諾」）：自動方法的注單，
 *  依 order_no、ticket_no 排序，每注一行 `order_no:ticket_no:號碼由小到大逗號分隔:第二區或空字串`，以 \n 連接（結尾無換行）。 */
function simCommitText(tickets: Pick<SimTicket, 'order_no' | 'ticket_no' | 'numbers' | 'extra'>[]): string {
  return [...tickets]
    .sort((a, b) => (a.order_no < b.order_no ? -1 : a.order_no > b.order_no ? 1 : a.ticket_no - b.ticket_no))
    .map((t) => `${t.order_no}:${t.ticket_no}:${[...t.numbers].sort((x, y) => x - y).join(',')}:${t.extra ?? ''}`)
    .join('\n')
}

/** 站主自己的注單（不公開）。 */
const NOT_USER_O = "o.source <> 'user' AND o.method <> 'user'"

/**
 * 模擬選號。full = true：站主用，完整內容（待開獎號碼、站主自己的注單）。
 * full = false：公開用，排除 source = 'user' 與 method 'user'；注單只列已對獎或已取消的；open 永遠是 null。
 */
async function buildSim(db: D1Database, game: GameCode, historyLimit: number, orderLimit: number, full: boolean): Promise<PrivateSimResponse> {
  const cost = SIM_COST[game]
  const vis = full ? '' : ` AND ${NOT_USER_O} AND t.method <> 'user'`
  const orderVis = full ? '' : ` AND o.status IN ('settled', 'cancelled') AND ${NOT_USER_O}`
  // 已對獎的期別（新到舊）：取開獎日、號碼、獎項名稱
  const settledWhere = `t.game = ? AND o.status = 'settled' AND t.target_period IS NOT NULL${vis}`
  const [perDraw, openAsOf, ordersRes] = await db.batch([
    // 每期 × 方法 × 獎項的彙總：成績表、累計損益都從這裡算（不用把每一注都撈回來）
    db.prepare(
      `SELECT t.target_period AS period, t.method, max(t.method_name) AS method_name, t.tier, count(*) AS n,
              coalesce(sum(t.prize), 0) AS prize, coalesce(sum(t.expected_prize), 0) AS expected_prize
       FROM ${SIM_TICKET_FROM} WHERE ${settledWhere}
       GROUP BY t.target_period, t.method, t.tier ORDER BY t.target_period`,
    ).bind(game),
    db.prepare("SELECT max(as_of_period) AS a FROM sim_orders WHERE game = ? AND status = 'open'").bind(game),
    db.prepare(
      `SELECT id, order_no, method, method_name, source, note, as_of_period, target_period, tickets, cost, status,
              prize, expected_prize, created_at, settled_at
       FROM sim_orders o WHERE game = ?${orderVis} ORDER BY as_of_period DESC, id DESC LIMIT ?`,
    ).bind(game, orderLimit),
  ])
  type Agg = { period: number; method: string; method_name: string; tier: number | null; n: number; prize: number; expected_prize: number }
  const aggs = perDraw.results as Agg[]
  const orderRows = ordersRes.results as SimOrderRow[]
  const asOf = (openAsOf.results[0] as { a: number | null } | undefined)?.a ?? null
  const periods = [...new Set(aggs.map((a) => a.period))].sort((a, b) => a - b)
  const histPeriods = periods.slice(-historyLimit).reverse()

  // 期別相關的開獎資料：累計損益要開獎日（全部已對獎期），對獎紀錄還要號碼與獎項名稱
  const draws = new Map<number, DrawRow>()
  if (periods.length) {
    const { results } = await db.prepare(
      `SELECT ${DRAW_COLS} FROM draws WHERE game = ? AND period IN (SELECT DISTINCT target_period FROM sim_tickets WHERE game = ? AND target_period IS NOT NULL)`,
    ).bind(game, game).all<DrawRow>()
    for (const r of results) draws.set(r.period, r)
  }
  const tierNames = new Map<number, Map<number, string>>()
  for (const [p, r] of draws) tierNames.set(p, new Map(parseJson<Prize[]>(r.prizes, []).map((x) => [x.tier, x.name])))

  // 要回傳完整每一注的：待開獎那批、對獎紀錄那幾期、注單列表裡的注單
  const histMin = histPeriods.length ? histPeriods[histPeriods.length - 1] : null
  const [openRes, histRes, orderTicketRes, userOrdersRes] = await db.batch([
    db.prepare(`SELECT ${SIM_TICKET_COLS} FROM ${SIM_TICKET_FROM} WHERE t.game = ? AND t.as_of_period = ? AND o.status = 'open' ${SIM_TICKET_ORDER}`)
      .bind(game, asOf ?? -1),
    db.prepare(`SELECT ${SIM_TICKET_COLS} FROM ${SIM_TICKET_FROM} WHERE ${settledWhere} AND t.target_period >= ? ${SIM_TICKET_ORDER}`)
      .bind(game, histMin ?? Number.MAX_SAFE_INTEGER),
    db.prepare(
      `SELECT ${SIM_TICKET_COLS} FROM ${SIM_TICKET_FROM}
       WHERE t.order_id IN (SELECT o.id FROM sim_orders o WHERE o.game = ?${orderVis} ORDER BY o.as_of_period DESC, o.id DESC LIMIT ?) ${SIM_TICKET_ORDER}`,
    ).bind(game, orderLimit),
    // 待開獎那批裡站主自己的注單（算承諾時排除）
    db.prepare("SELECT o.id FROM sim_orders o WHERE o.game = ? AND o.as_of_period = ? AND o.status = 'open' AND NOT (" + NOT_USER_O + ')')
      .bind(game, asOf ?? -1),
  ])
  const conv = (rows: unknown[]) => (rows as SimTicketRow[]).map((r) => toSimTicket(r, tierNames))
  const userOrderIds = new Set((userOrdersRes.results as { id: number }[]).map((r) => r.id))

  // ---- 待開獎：站主看完整號碼；公開只給承諾（期別、產生時間、注數、雜湊），只算自動方法 ----
  const openTickets = sortTickets(conv(openRes.results))
  const open = full && asOf !== null && openTickets.length ? { as_of_period: asOf, tickets: openTickets } : null
  const autoOpen = openTickets.filter((t) => t.method !== 'user' && !userOrderIds.has(t.order_id))
  let pending: SimPending | null = null
  if (asOf !== null && autoOpen.length) {
    pending = {
      period: asOf + 1,   // 參考用：跨年時新年度第 1 期不是 +1，畫面以 as_of_period 為準
      as_of_period: asOf,
      generatedAt: autoOpen.map((t) => t.created_at).sort()[0],
      tickets: autoOpen.length,
      hash: await sha256Hex(simCommitText(autoOpen)),
    }
  }

  // ---- 各方法成績（只算已對獎；已取消的注單不算） ----
  const byMethod = new Map<string, SimMethodSummary>()
  const tierRank = new Map<string, number>()
  for (const a of aggs) {
    let m = byMethod.get(a.method)
    if (!m) {
      m = { method: a.method, method_name: a.method_name, tickets: 0, cost: 0, prize: 0, net: 0, return_pct: null, wins: 0, expected_prize: 0, by_tier: {} }
      byMethod.set(a.method, m)
    }
    m.tickets += a.n
    m.prize += a.prize
    m.expected_prize += a.expected_prize
    if ((a.tier ?? 0) > 0) m.wins += a.n
    const name = tierNameOf(a.tier ?? 0, tierNames.get(a.period)) ?? '沒中'
    m.by_tier[name] = (m.by_tier[name] ?? 0) + a.n
    tierRank.set(name, a.tier ?? 0)
  }
  // 獎項照大到小（頭獎 → 普獎 → 沒中）
  const rankOf = (k: string) => { const t = tierRank.get(k) ?? 0; return t === 0 ? Infinity : t }
  for (const m of byMethod.values()) {
    m.by_tier = Object.fromEntries(Object.entries(m.by_tier).sort(([a], [b]) => rankOf(a) - rankOf(b)))
  }
  const methods = [...byMethod.values()].sort((a, b) => methodRank(a.method) - methodRank(b.method))
  for (const m of methods) {
    m.cost = m.tickets * cost
    m.net = m.prize - m.cost
    m.return_pct = m.cost > 0 ? (m.prize / m.cost) * 100 : null
  }

  // ---- 累計損益：每期一列；某方法那期沒有注單就沿用上一期的累計 ----
  const cum: Record<string, number> = Object.fromEntries(methods.map((m) => [m.method, 0]))
  let cumExpected = 0
  const curve: SimCurvePoint[] = periods.map((p) => {
    const rows = aggs.filter((a) => a.period === p)
    let n = 0, ex = 0
    for (const a of rows) {
      cum[a.method] += a.prize - a.n * cost
      n += a.n
      ex += a.expected_prize
    }
    // 理論期望：這期每注的平均期望獎金 − 每注金額，乘上每個方法的注數（5 注）
    if (n > 0) cumExpected += (ex / n - cost) * SIM_TICKETS_PER_METHOD
    return { period: p, draw_date: draws.get(p)?.draw_date ?? '', ...cum, expected: Math.round(cumExpected * 100) / 100 }
  })

  // ---- 對獎紀錄 ----
  const histTickets = conv(histRes.results)
  const history: SimHistoryDraw[] = histPeriods.map((p) => {
    const d = draws.get(p)
    return {
      period: p, draw_date: d?.draw_date ?? '',
      numbers: d ? [d.n1, d.n2, d.n3, d.n4, d.n5, d.n6] : [], extra: d?.extra ?? 0,
      tickets: sortTickets(histTickets.filter((t) => t.target_period === p)),
    }
  })

  // ---- 注單 ----
  const orderTickets = conv(orderTicketRes.results)
  // 同一期內照方法的固定順序（自己挑的放最後，U1、U2…）
  const ordered = [...orderRows].sort((a, b) => b.as_of_period - a.as_of_period || methodRank(a.method) - methodRank(b.method) || a.id - b.id)
  const orders: SimOrder[] = ordered.map((o) => ({
    order_id: o.id, order_no: o.order_no, method: o.method, method_name: o.method_name, source: o.source, note: o.note,
    as_of_period: o.as_of_period, target_period: o.target_period, tickets: o.tickets, cost: o.cost, status: o.status,
    prize: o.prize, expected_prize: o.expected_prize, created_at: o.created_at, settled_at: o.settled_at,
    items: orderTickets.filter((t) => t.order_id === o.id).sort((a, b) => a.ticket_no - b.ticket_no),
  }))

  return { game, cost_per_ticket: cost, pending, open, methods, curve, history, orders }
}

// ---------- 共用的 handler（公開與站主路由共用，只差在 full） ----------
type Ctx = Context<Env>

async function findReport(db: D1Database, slug: string, includeHidden: boolean): Promise<ReportRow | null> {
  if (includeHidden) return db.prepare(`SELECT ${META_COLS}, charts FROM reports WHERE slug = ?`).bind(slug).first<ReportRow>()
  try {
    return await db.prepare(`SELECT ${META_COLS}, charts FROM reports WHERE slug = ? AND hidden = 0`).bind(slug).first<ReportRow>()
  } catch (err) {
    // D1 還沒有 hidden 欄位 → 還沒有隱藏報表
    if (!isNoHiddenColumn(err)) throw err
    return db.prepare(`SELECT ${META_COLS}, charts FROM reports WHERE slug = ?`).bind(slug).first<ReportRow>()
  }
}

async function reportHandler(c: Ctx, full: boolean) {
  const slug = c.req.param('slug') ?? ''
  if (!SLUG_RE.test(slug)) return c.json({ error: 'slug 格式不正確' }, 400)
  const r = await findReport(c.env.DB, slug, full)
  if (!r) return c.json({ error: '找不到這份報表' }, 404)
  return c.json(await reportDetail(c.env.DB, r, full))
}

async function simHandler(c: Ctx, full: boolean) {
  const game = c.req.query('game')
  const limitQ = c.req.query('limit') ?? '30'
  const orderLimitQ = c.req.query('order_limit') ?? '50'
  if (!isGame(game)) return c.json({ error: 'game 只能是 super638 或 lotto649' }, 400)
  if (!/^\d+$/.test(limitQ) || !/^\d+$/.test(orderLimitQ)) return c.json({ error: 'limit、order_limit 要是非負整數' }, 400)
  const limit = Math.min(Math.max(Number(limitQ), 1), MAX_LIMIT)
  const orderLimit = Math.min(Math.max(Number(orderLimitQ), 1), MAX_LIMIT)
  let body: PrivateSimResponse
  try {
    body = await buildSim(c.env.DB, game, limit, orderLimit, full)
  } catch (err) {
    // 還沒同步過模擬選號（D1 沒有這兩張表）→ 當作沒有資料
    if (!/no such table/i.test(String(err))) throw err
    body = emptySim(game)
  }
  return full ? c.json(body) : c.json(publicSim(body))
}

const isPrivatePath = (p: string) => /^\/api\/private(\/|$)/.test(p)

const app = new Hono<Env>()
  .basePath('/api')
  // 瀏覽器快取：
  // - /api/private/*：一律 private, no-store（含錯誤回應）。
  // - /reports/:slug 發布後凍結，內容不會變 → 1 小時（站主專用的資料表在產生回應前就已拿掉）。
  // - 清單、最新一期、歷史、狀態 → 60 秒，之後 5 分鐘內先用舊的、背景更新。
  // - 其餘（/sim 每期對獎會變、錯誤回應）→ no-store。
  .use('*', async (c, next) => {
    await next()
    const p = c.req.path
    let cc = 'no-store'
    if (isPrivatePath(p)) cc = 'private, no-store'
    else if (c.res.status === 200) {
      // private：不讓共用快取（proxy、CDN）存起來。
      // 報表詳情改成 5 分鐘：發布後強制重跑（lab rerun）時，瀏覽器不會卡在舊版一小時。
      if (/^\/api\/reports\/[^/]+$/.test(p)) cc = 'private, max-age=300'
      else if (/^\/api\/(reports|latest|draws|status)(\/|$)/.test(p)) cc = 'private, max-age=60, stale-while-revalidate=300'
    }
    c.header('Cache-Control', cc)
  })
  // 站主專區：全部先過 Access JWT 驗證（_access.ts）
  .use('/private/*', requireOwner())
  .use('/private', requireOwner())
  .get('/latest', async (c) => {
    const out: Partial<Record<GameCode, Draw | null>> = {}
    for (const g of GAMES) {
      const r = await c.env.DB.prepare(`SELECT ${DRAW_COLS} FROM draws WHERE game = ? ORDER BY period DESC LIMIT 1`)
        .bind(g)
        .first<DrawRow>()
      out[g] = r ? toDraw(r) : null
    }
    return c.json(out as Record<GameCode, Draw | null>)
  })
  .get('/draws', async (c) => {
    const game = c.req.query('game')
    const from = c.req.query('from')
    const to = c.req.query('to')
    const limitQ = c.req.query('limit') ?? '50'
    const offsetQ = c.req.query('offset') ?? '0'
    if (game !== undefined && !isGame(game)) return c.json({ error: 'game 只能是 super638 或 lotto649' }, 400)
    if (from !== undefined && !isDate(from)) return c.json({ error: 'from 要是 YYYY-MM-DD' }, 400)
    if (to !== undefined && !isDate(to)) return c.json({ error: 'to 要是 YYYY-MM-DD' }, 400)
    if (!/^\d+$/.test(limitQ) || !/^\d+$/.test(offsetQ)) return c.json({ error: 'limit、offset 要是非負整數' }, 400)
    const limit = Math.min(Math.max(Number(limitQ), 1), MAX_LIMIT)
    const offset = Number(offsetQ)

    const where: string[] = []
    const args: (string | number)[] = []
    if (game) { where.push('game = ?'); args.push(game) }
    if (from) { where.push('draw_date >= ?'); args.push(from) }
    if (to) { where.push('draw_date <= ?'); args.push(to) }
    const w = where.length ? `WHERE ${where.join(' AND ')}` : ''

    const total = await c.env.DB.prepare(`SELECT count(*) AS n FROM draws ${w}`).bind(...args).first<{ n: number }>()
    const { results } = await c.env.DB.prepare(
      `SELECT ${DRAW_COLS} FROM draws ${w} ORDER BY draw_date DESC, period DESC LIMIT ? OFFSET ?`,
    )
      .bind(...args, limit, offset)
      .all<DrawRow>()
    const body: DrawList = { total: total?.n ?? 0, items: results.map(toDraw) }
    return c.json(body)
  })
  .get('/draws/:game/:period', async (c) => {
    const { game, period } = c.req.param()
    if (!isGame(game)) return c.json({ error: 'game 只能是 super638 或 lotto649' }, 400)
    if (!/^\d{1,12}$/.test(period)) return c.json({ error: 'period 要是數字' }, 400)
    const r = await c.env.DB.prepare(`SELECT ${DRAW_COLS} FROM draws WHERE game = ? AND period = ?`)
      .bind(game, Number(period))
      .first<DrawRow>()
    if (!r) return c.json({ error: '找不到這一期' }, 404)
    return c.json(toDraw(r))
  })
  .get('/reports', async (c) => {
    const game = c.req.query('game')
    if (game !== undefined && !isGame(game)) return c.json({ error: 'game 只能是 super638 或 lotto649' }, 400)
    // 隱藏報表（hidden = 1）不列；D1 還沒有 hidden 欄位（還沒發布過新版 pipeline）時就是全部都不隱藏
    const list = (hiddenFilter: boolean) => {
      const where = [hiddenFilter ? 'hidden = 0' : '', game ? 'game = ?' : ''].filter(Boolean)
      const sql = `SELECT ${META_COLS} FROM reports ${where.length ? `WHERE ${where.join(' AND ')}` : ''} ORDER BY published_at DESC`
      const stmt = c.env.DB.prepare(sql)
      return (game ? stmt.bind(game) : stmt).all<ReportRow>()
    }
    let rows: ReportRow[]
    try {
      rows = (await list(true)).results
    } catch (err) {
      if (!isNoHiddenColumn(err)) throw err
      rows = (await list(false)).results
    }
    return c.json(rows.map(toMeta))
  })
  // 公開：隱藏報表 404；站主專用資料表（private = 1）拿掉，privateCount = 拿掉幾個
  .get('/reports/:slug', (c) => reportHandler(c, false))
  .get('/sim', (c) => simHandler(c, false))
  .get('/status', async (c) => {
    const { results } = await c.env.DB.prepare('SELECT key, value FROM sync_state').all<{ key: string; value: string }>()
    const m = new Map(results.map((r) => [r.key, parseJson<unknown>(r.value, null)]))
    const body: Status = { last_sync: m.get('last_sync') ?? null, last_update_status: m.get('last_update_status') ?? null }
    return c.json(body)
  })
  // ---------- 站主專區 ----------
  .get('/private/whoami', (c) => c.json({ email: c.get('ownerEmail') } satisfies WhoAmI))
  .get('/private/reports/:slug', (c) => reportHandler(c, true))
  .get('/private/hidden', (c) => c.json(HIDDEN_REPORTS))
  .get('/private/sim', (c) => simHandler(c, true))
  // 隱藏報表的入口：某策略在某彩種最新的一份（網站只留每個系列的最新一版，舊版發布時已移除）。
  // 只回 hidden = 1 的報表；一般報表用這個路徑查會是 404。
  .get('/private/hidden/:strategy', async (c) => {
    const strategy = c.req.param('strategy')
    const game = c.req.query('game')
    if (!/^[a-z0-9_]{1,40}$/.test(strategy)) return c.json({ error: 'strategy 格式不正確' }, 400)
    if (!isGame(game)) return c.json({ error: 'game 只能是 super638 或 lotto649' }, 400)
    // slug = <策略>_<s638|l649>_<截至期別>[_參數]；LIKE 先縮小範圍，再用正規式確認前綴剛好是這個策略
    const prefix = `${strategy}_${GAME_SHORT[game]}_`
    let rows: ReportRow[]
    try {
      rows = (await c.env.DB.prepare(
        `SELECT ${META_COLS}, charts FROM reports WHERE hidden = 1 AND game = ? AND slug LIKE ? ESCAPE '\\'
         ORDER BY as_of_period DESC, published_at DESC`,
      ).bind(game, `${prefix.replace(/_/g, '\\_')}%`).all<ReportRow>()).results
    } catch (err) {
      if (isNoHiddenColumn(err)) return c.json({ error: '找不到這份報表' }, 404)
      throw err
    }
    const r = rows.find((x) => new RegExp(`^${prefix}\\d+`).test(x.slug))
    if (!r) return c.json({ error: '找不到這份報表' }, 404)
    return c.json(await reportDetail(c.env.DB, r, true))
  })

app.notFound((c) => c.json({ error: 'not found' }, 404))
app.onError((err, c) => {
  console.error(err)
  return c.json({ error: '伺服器錯誤' }, 500)
})

export type AppType = typeof app
export const onRequest = handle(app)
