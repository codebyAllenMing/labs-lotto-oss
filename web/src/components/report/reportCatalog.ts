// 報表清單頁用的分類與一句話說明（給人看的文件，不是報表資料；放在前端，不用重新發布報表）。
//
// 策略名稱從 slug 取：slug = <策略>_<s638|l649>_<截至期別>[_參數後綴]。
// 同一個策略＋同一組參數（slug 去掉彩種與期別）= 一個「系列」，清單上兩個彩種排在同一列。
// 新策略沒登記在這裡也能顯示：回測（kind = backtest）自動歸到「選號策略回測」，其餘歸到「其他」。
// 說明裡會隨資料變動的數字（策略數、規則數）後面標「寫這段時」的時間（AS_WRITTEN），不假裝是即時的。
import type { ReportMeta } from '../../../functions/api/types'

export type GroupId = 'ranking' | 'numbers' | 'money' | 'calendar' | 'road' | 'predict' | 'backtest' | 'other'

/** 說明文字裡寫死的數字是什麼時候的（LearnPage、chartHelp 也用同一個標示）。 */
export const AS_WRITTEN = '寫這段時：2026-11'

export type ReportGroup = { id: GroupId; title: string; desc: string }

/** 顯示順序就是這個陣列的順序。 */
export const REPORT_GROUPS: ReportGroup[] = [
  { id: 'ranking', title: '總覽與排行', desc: '先看這裡：所有選號回測放在一起比，並和電腦隨機選號對照。' },
  { id: 'numbers', title: '號碼頻率與分布', desc: '各號碼開出的次數、間隔、配對與和值，和純隨機時的理論範圍對照。' },
  { id: 'money', title: '獎金、分獎與包牌', desc: '買一注平均值多少、大家愛選哪些號碼（影響中了跟幾個人分）、包牌保證什麼。都不影響中獎機率。' },
  { id: 'calendar', title: '開獎日曆與銷售', desc: '每個開獎日的銷售額，看什麼時候大家買得多。' },
  { id: 'road', title: '看路（百家樂玩法）', desc: '把每一期當成一局，檢驗「看路」押單雙、大小到底有沒有用。' },
  { id: 'predict', title: '預測與過度擬合', desc: '用機器學習或大量規則「預測」下一期，再用往前驗證（只用當時已知的資料）看成績，和理論值、隨機亂猜對照。' },
  { id: 'backtest', title: '選號策略回測', desc: '每期只用之前的資料選一注，用實際獎金算損益，和電腦隨機選號比。' },
  { id: 'other', title: '其他', desc: '還沒有分類的報表。' },
]
export const GROUP_IDS = REPORT_GROUPS.map((g) => g.id)

/** 回測群組裡再分小段（只為了好掃視；順序即顯示順序）。 */
export const BACKTEST_FAMILIES = [
  { id: 'history', title: '看過去的開獎選號' },
  { id: 'shape', title: '限定號碼形狀，其餘隨機' },
  { id: 'control', title: '對照組' },
  { id: 'other', title: '其他選號方式' },
] as const
export type FamilyId = (typeof BACKTEST_FAMILIES)[number]['id']

type StrategyInfo = { group: GroupId; desc: string; family?: FamilyId }

/** 順序即同一群組內的顯示順序。 */
const STRATEGIES: Record<string, StrategyInfo> = {
  strategy_ranking: { group: 'ranking', desc: `所有選號回測（${AS_WRITTEN}，17 種）放在一起，比固定獎回收率（不算很少開出的大獎）和有中獎的期數比例，並和 1,000 組電腦隨機選號對照；含大獎的報酬率另外列出。` },

  recent_frequency: { group: 'numbers', desc: '各號碼近 10–100 期開出幾次，以及用近期頻率當下期機率到底準不準。' },
  gap_boxplot: { group: 'numbers', desc: '每個號碼隔幾期才再開出（箱形圖），和目前遺漏期數、理論分布對照。' },
  pair_heatmap: { group: 'numbers', desc: '任兩個號碼一起開出的次數（熱力圖），和隨機時的期望對照。' },
  sum_distribution: { group: 'numbers', desc: '第一區 6 個號碼總和的分布，和完全隨機時的理論分布對照。' },
  randomness_audit: { group: 'numbers', desc: '用 20 多項檢查看開出的號碼像不像公平的隨機開獎，並做多重檢定校正。' },

  ticket_ev: { group: 'money', desc: '每一期買一注平均能拿回多少錢（稅前、稅後），彩池要多大才打平，歷史上哪些期別超過價錢。' },
  number_popularity: { group: 'money', desc: '從每期各獎項的中獎人數反推大家愛選哪些號碼（生日、月份號碼比較熱門），以及冷門組合中頭獎時平均能多分多少；不影響中獎機率。' },
  wheel_backtest: { group: 'money', desc: '包牌（全包、縮水）要花多少、開出幾個號碼時保證中什麼，以及歷史回測和同樣預算亂買的比較。' },


  sales_calendar: { group: 'calendar', desc: '每個開獎日的銷售額畫在日曆上，加上歷年總銷售額。' },

  baccarat_road: { group: 'road', desc: '看第二區單雙、第二區大小、第一區和值大小的「路」，27 條看路規則的勝率與檢定。' },

  ml_predict: { group: 'predict', desc: '用梯度提升、邏輯迴歸等模型算每個號碼下一期的機率，往前驗證前 6 名平均命中幾個，和理論值、隨機亂猜對照。各方法對下一期的輸出只在站主專區顯示。' },
  evolve_overfit: { group: 'predict', desc: `讓電腦從大量選號規則（${AS_WRITTEN}，2,300 多條）裡挑過去最準的一條，再拿去測沒看過的期數：成績掉回理論；完全隨機的假資料也挑得出一樣「準」的規則。` },

  hot_numbers: { group: 'backtest', family: 'history', desc: '選最近一段期間出現最多次的 6 個號碼。' },
  cold_numbers: { group: 'backtest', family: 'history', desc: '選最久沒開出的 6 個號碼。' },
  hot_cold_mix: { group: 'backtest', family: 'history', desc: '最近最常出現的 3 個號碼，加上最少出現的 3 個。' },
  overdue_ratio: { group: 'backtest', family: 'history', desc: '選「遺漏期數 ÷ 平均間隔」最大的 6 個號碼。' },
  momentum: { group: 'backtest', family: 'history', desc: '選近期出現率比長期「升溫」最多的 6 個號碼。' },
  repeat_last: { group: 'backtest', family: 'history', desc: '直接買上一期開出的號碼。' },
  neighbor_numbers: { group: 'backtest', family: 'history', desc: '選上一期開出號碼的隔壁號碼（±1）。' },
  pair_frequency: { group: 'backtest', family: 'history', desc: '從最近最常一起開出的號碼配對，逐步湊成 6 個號碼。' },
  unpopular_high: { group: 'backtest', family: 'history', desc: '只選 32 以上、最久沒開出的號碼（生日選號少用的號碼）。' },

  balanced_shape: { group: 'backtest', family: 'shape', desc: '隨機選一組奇偶 3:3、大小 3:3 的號碼。' },
  sum_center: { group: 'backtest', family: 'shape', desc: '隨機選一組和值落在歷史中間 50% 的號碼。' },
  zone_spread: { group: 'backtest', family: 'shape', desc: '號碼池切成六區，每區隨機選一個號碼。' },
  no_consecutive: { group: 'backtest', family: 'shape', desc: '隨機選一組沒有連號、同尾數最多 2 個的號碼。' },

  fixed_numbers: { group: 'backtest', family: 'control', desc: '每一期都買同一注（1 2 3 4 5 6），當作對照組。' },
}
const STRATEGY_ORDER = Object.keys(STRATEGIES)

export type ParsedSlug = { strategy: string; gameCode: string | null; period: number | null; suffix: string }

/** slug → 策略名稱、彩種代碼、截至期別、參數後綴。格式不符時整個 slug 當策略名稱。 */
export function parseSlug(slug: string): ParsedSlug {
  const m = /^(.+?)_(s638|l649)_(\d+)(.*)$/.exec(slug)
  if (!m) return { strategy: slug, gameCode: null, period: null, suffix: '' }
  return { strategy: m[1], gameCode: m[2], period: Number(m[3]), suffix: m[4] }
}

export function strategyInfo(strategy: string, kind: string | null): StrategyInfo | null {
  return STRATEGIES[strategy] ?? (kind === 'backtest' ? { group: 'backtest', family: 'other', desc: '' } : null)
}
export function groupOf(strategy: string, kind: string | null): GroupId {
  return strategyInfo(strategy, kind)?.group ?? 'other'
}
export function strategyRank(strategy: string): number {
  const i = STRATEGY_ORDER.indexOf(strategy)
  return i < 0 ? STRATEGY_ORDER.length : i
}

/** 標題去掉「｜彩種｜截至 期別」（清單上這兩項另外顯示）。 */
export function baseTitle(title: string): string {
  return title.split('｜')[0].trim()
}

/** 參數說明（同一策略有多個系列時用來區分）：window → 近 N 期；回測共用的 runs／seed 不顯示。 */
export function paramLabel(params: Record<string, unknown>): string {
  return Object.entries(params ?? {})
    .filter(([k]) => k !== 'runs' && k !== 'seed')
    .map(([k, v]) => (k === 'window' ? `近 ${v} 期` : `${k}=${v}`))
    .join('，')
}

/** 排序用：同策略多個系列時，依 window 數字由小到大。 */
export function paramSortKey(params: Record<string, unknown>): number {
  const w = Number((params ?? {}).window)
  return Number.isFinite(w) ? w : Number.MAX_SAFE_INTEGER
}

export type SeriesRow = {
  key: string
  strategy: string
  group: GroupId
  family: FamilyId | null
  title: string
  label: string
  desc: string
  kind: string | null
  /** 彩種 → 該彩種這個系列的最新一份 */
  byGame: Record<string, ReportMeta>
  sortKey: number
}

/** 把報表依「系列」合併（兩個彩種同一列）。 */
export function buildSeries(reports: ReportMeta[]): SeriesRow[] {
  const map = new Map<string, SeriesRow>()
  const multi = new Map<string, Set<string>>()
  for (const r of reports) {
    const p = parseSlug(r.slug)
    const set = multi.get(p.strategy) ?? new Set<string>()
    set.add(p.suffix)
    multi.set(p.strategy, set)
  }
  for (const r of reports) {
    const p = parseSlug(r.slug)
    const key = `${p.strategy}${p.suffix}`
    const info = strategyInfo(p.strategy, r.kind)
    let row = map.get(key)
    if (!row) {
      row = {
        key,
        strategy: p.strategy,
        group: info?.group ?? 'other',
        family: info?.group === 'backtest' ? (info.family ?? 'other') : null,
        title: baseTitle(r.title),
        label: (multi.get(p.strategy)?.size ?? 0) > 1 ? paramLabel(r.params) : '',
        desc: info?.desc || firstLine(r.description),
        kind: r.kind,
        byGame: {},
        sortKey: paramSortKey(r.params),
      }
      map.set(key, row)
    }
    const g = r.game ?? '_'
    const prev = row.byGame[g]
    if (!prev || (r.as_of_period ?? 0) > (prev.as_of_period ?? 0)) row.byGame[g] = r
  }
  return [...map.values()].sort(
    (a, b) => strategyRank(a.strategy) - strategyRank(b.strategy) || a.strategy.localeCompare(b.strategy) || a.sortKey - b.sortKey,
  )
}

/** 清單上的顯示順序：主題（REPORT_GROUPS）→ 回測小段（BACKTEST_FAMILIES）→ 系列。報表頁的上一份／下一份也照這個順序。 */
export function orderedSeries(reports: ReportMeta[]): SeriesRow[] {
  const gi = (g: GroupId) => GROUP_IDS.indexOf(g)
  const fi = (f: FamilyId | null) => BACKTEST_FAMILIES.findIndex((x) => x.id === f)
  return buildSeries(reports).sort((a, b) => gi(a.group) - gi(b.group) || fi(a.family) - fi(b.family))
}

/** 說明只取第一行。 */
export function firstLine(s: string | null): string {
  return (s ?? '').split(/\r?\n/)[0].trim()
}

/** 搜尋用：去空白、轉小寫（全形空白也去掉）。 */
export function norm(s: string): string {
  return s.toLowerCase().replace(/[\s　]+/g, '')
}
