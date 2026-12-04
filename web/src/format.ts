import type { GameCode, Prize } from './api'

export const GAME_NAMES: Record<GameCode, string> = { super638: '威力彩', lotto649: '大樂透' }
export const EXTRA_LABEL: Record<GameCode, string> = { super638: '第二區', lotto649: '特別號' }
/** 號碼池說明：威力彩第二區是獨立的 1–8，大樂透特別號和第一區同一池。 */
export const EXTRA_HINT: Record<GameCode, string> = {
  super638: '第二區：獨立號碼池 01–08，可以和第一區的號碼重複',
  lotto649: '特別號：和前 6 個號碼同一池（01–49），不會重複',
}
/** 浮動獎項（依比例分配、沒人中會累積）：威力彩頭、貳獎；大樂透頭～肆獎（參、肆獎實際上每期都有人中）。docs/rules.md */
export const FLOATING_TIERS: Record<GameCode, readonly number[]> = { super638: [1, 2], lotto649: [1, 2, 3, 4] }
/** 頭獎保底：有人中而彩池不到這個金額時，以此金額計算（台彩《電腦型彩券遊戲規則暨相關事項說明》） */
export const JACKPOT_FLOOR_TEXT: Record<GameCode, string> = { super638: '2 億', lotto649: '1 億' }
/** 本期彩池 = 本期分配（prize）＋前期累積（last_prize）。D1 舊列沒有 last_prize 時回 null。 */
export function prizePool(p: Prize | null | undefined): number | null {
  if (!p || p.prize == null || p.last_prize == null) return null
  return p.prize + p.last_prize
}
export const KIND_NAMES: Record<string, string> = { backtest: '回測' }

export function gameName(code: string | null | undefined): string {
  return code && code in GAME_NAMES ? GAME_NAMES[code as GameCode] : (code ?? '跨彩種')
}
export function kindName(kind: string | null | undefined): string {
  return kind && kind in KIND_NAMES ? KIND_NAMES[kind] : '自由'
}

const nf = new Intl.NumberFormat('zh-TW')
const nf1 = new Intl.NumberFormat('zh-TW', { maximumFractionDigits: 1 })
const nf2 = new Intl.NumberFormat('zh-TW', { maximumFractionDigits: 2 })
export function money(v: number | null | undefined): string {
  return v === null || v === undefined ? '—' : `${nf.format(v)} 元`
}
/** 金額縮寫：5,380 萬、1.7 億（完整數字用 money() 放在 title）。 */
export function moneyShort(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  const a = Math.abs(v)
  if (a >= 1e8) return `${nf2.format(v / 1e8)} 億`
  if (a >= 1e4) return `${nf.format(Math.round(v / 1e4))} 萬`
  return `${nf.format(v)} 元`
}
export function num(v: unknown): string {
  return typeof v === 'number' ? nf.format(v) : v === null || v === undefined ? '—' : String(v)
}
/** 百分比（含正負號），例如 −71.3%。 */
export function pct(v: unknown): string {
  if (typeof v !== 'number' || !Number.isFinite(v)) return '—'
  const s = nf1.format(Math.abs(v))
  return `${v < 0 ? '−' : v > 0 ? '+' : ''}${s}%`
}
/** 比例（不加正負號），例如回收率 18.4%。 */
export function ratio(v: unknown): string {
  return typeof v === 'number' && Number.isFinite(v) ? `${nf1.format(v)}%` : '—'
}
export function pad2(n: number): string {
  return String(n).padStart(2, '0')
}
const WEEK = ['日', '一', '二', '三', '四', '五', '六']
/** 'YYYY-MM-DD' → '四'（用 UTC 算，避免時區位移）。 */
export function weekday(ymd: string): string {
  const d = new Date(`${ymd.slice(0, 10)}T00:00:00Z`)
  return Number.isNaN(d.getTime()) ? '' : WEEK[d.getUTCDay()]
}
/** ISO 時間 → 'YYYY-MM-DD HH:mm'（照原字串的時區，不轉換）。 */
export function dateTime(iso: string): string {
  return iso.slice(0, 16).replace('T', ' ')
}
