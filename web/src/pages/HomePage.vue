<script setup lang="ts">
// 首頁（Almanac）：兩彩種最新一期各一張印刷頁（桌面並排、手機上下排）＋最新 5 個報表系列
// （同一系列兩個彩種合成一列，彩種標籤各自連到那一份；桌面是表格，手機是清單）
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { api, GAMES, type Draw, type GameCode, type ReportDetail, type ReportMeta } from '../api'
import { useAsync } from '../composables/useAsync'
import { gameName, kindName, num, pct, ratio, weekday } from '../format'
import { buildSeries } from '../components/report/reportCatalog'
import DrawCard from '../components/DrawCard.vue'
import StateView from '../components/StateView.vue'

const latest = useAsync(() => api.latest())
// 固定順序：威力彩、大樂透（桌面並排、手機上下排）
const ordered = computed<GameCode[]>(() => [...GAMES])
// 頁首那一行日期：兩彩種裡最近的一次開獎日
const asOf = computed(() => {
  const dates = GAMES.map((g) => latest.data.value?.[g]?.draw_date).filter((d): d is string => !!d)
  return dates.length ? dates.sort().at(-1)! : null
})

// 「連 N 期槓龜」：往前抓最近 LOOKBACK 期，從最新一期開始數頭獎 winner_count 為 0 的連續期數
const LOOKBACK = 60
const recent = useAsync(async () => {
  const [a, b] = await Promise.all(GAMES.map((g) => api.draws({ game: g, limit: LOOKBACK })))
  return { [GAMES[0]]: a.items, [GAMES[1]]: b.items } as Record<GameCode, Draw[]>
})
function streak(g: GameCode) {
  const items = recent.data.value?.[g]
  if (!items?.length) return null
  let n = 0
  for (const d of items) {
    const top = d.prizes.find((p) => p.tier === 1)
    if (!top || top.winner_count !== 0) break
    n++
  }
  return n > 0 ? { n, capped: n === items.length && items.length === LOOKBACK } : null
}

// 最新 5 個系列（依該系列最近的發布時間）；回測類再抓明細，從 overview 取「固定獎回收率（%）」（舊版回測沒有這一列，改取「報酬率（%）」）
type Ret = { kind: 'fixed' | 'roi'; strategy: number | null; random: number | null }
type Row = { key: string; title: string; kind: string | null; items: ReportMeta[] }
const reports = useAsync(() => api.reports())
const rows = computed<Row[]>(() => {
  const newest = (s: { byGame: Record<string, ReportMeta> }) =>
    Object.values(s.byGame).reduce((m, r) => (r.published_at > m ? r.published_at : m), '')
  return buildSeries(reports.data.value ?? [])
    .sort((a, b) => newest(b).localeCompare(newest(a)))
    .slice(0, 5)
    .map((s) => ({
      key: s.key,
      title: s.label ? `${s.title}（${s.label}）` : s.title,
      kind: s.kind,
      items: [...GAMES.map((g) => s.byGame[g]), s.byGame._].filter((r): r is ReportMeta => !!r),
    }))
})
const hasBacktest = computed(() => rows.value.some((r) => r.kind === 'backtest'))
// 隨機對照的組數（回測參數 runs；預設 100）
const runsText = computed(() => {
  const set = new Set(rows.value.flatMap((r) => r.items).filter((r) => r.kind === 'backtest').map((r) => Number(r.params?.runs ?? 100)))
  return [...set].map((n) => num(n)).join('／') || '100'
})
const returns = useAsync(async () => {
  const list = rows.value.flatMap((r) => r.items).filter((r) => r.kind === 'backtest')
  const out: Record<string, Ret> = {}
  await Promise.all(
    list.map(async (r) => {
      try {
        const ret = pickReturn(await api.report(r.slug))
        if (ret) out[r.slug] = ret
      } catch { /* 取不到就不顯示數字 */ }
    }),
  )
  return out
}, [rows])

/** 新版回測：固定獎回收率（不帶正負號）；舊版回測：標明「報酬率」，免得和回收率混在同一欄看不出來。 */
function retText(r: Ret | undefined, which: 'strategy' | 'random'): string {
  if (!r || r[which] === null) return '—'
  return r.kind === 'fixed' ? ratio(r[which]) : `淨報酬率 ${pct(r[which])}`
}

function pickReturn(d: ReportDetail): Ret | null {
  const ds = d.datasets.overview
  if (!ds) return null
  const find = (name: string) => ds.rows.find((r) => typeof r[0] === 'string' && r[0].startsWith(name))
  const fixed = find('固定獎回收率')
  const row = fixed ?? find('報酬率')
  if (!row) return null
  const col = (name: string) => {
    const v = row[ds.columns.indexOf(name)]
    return typeof v === 'number' ? v : null
  }
  // 中位數代表一般情況（平均會被一兩組中大獎的隨機結果拉高）；舊版回測沒有這一欄就不顯示
  return { kind: fixed ? 'fixed' : 'roi', strategy: col('strategy'), random: col('random_median') }
}
</script>

<template>
  <div class="home">
    <header class="page-head">
      <h1>最新開獎</h1>
      <p v-if="asOf">資料截至 <time :datetime="asOf" class="num">{{ asOf }}</time>（週{{ weekday(asOf) }}）</p>
    </header>

    <StateView :loading="latest.loading.value" :error="latest.error.value" :empty="!latest.data.value">
      <div class="draws">
        <template v-for="g in GAMES" :key="g">
          <DrawCard v-if="latest.data.value?.[g]" :draw="latest.data.value[g]!" :streak="streak(g)" :style="{ '--o': ordered.indexOf(g) }" class="cell" />
          <section v-else class="sheet cell" :style="{ '--o': ordered.indexOf(g) }">
            <h2 class="none-title">{{ gameName(g) }}</h2>
            <p class="muted small">還沒有{{ gameName(g) }}的資料。</p>
          </section>
        </template>
      </div>
    </StateView>

    <section class="reports">
      <div class="section-head">
        <h2>最新報表</h2>
        <RouterLink to="/reports" class="all">全部報表</RouterLink>
      </div>
      <StateView :loading="reports.loading.value" :error="reports.error.value" :empty="!reports.data.value?.length" empty-text="還沒有發布的報表">
        <div class="sheet">
          <!-- 桌面：表格；同一系列的兩個彩種在同一列，彩種／期別／數字各一行 -->
          <table class="plain rep">
            <thead>
              <tr>
                <th>報表</th>
                <th>彩種</th>
                <th class="kind">類型</th>
                <th class="num-r">截至期別</th>
                <th v-if="hasBacktest" class="num-r">固定獎回收率</th>
                <th v-if="hasBacktest" class="num-r">隨機中位數（{{ runsText }} 組）</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="s in rows" :key="s.key">
                <td class="title"><RouterLink :to="`/reports/${s.items[0].slug}`" class="clamp" :title="s.title">{{ s.title }}</RouterLink></td>
                <td class="game"><RouterLink v-for="r in s.items" :key="r.slug" :to="`/reports/${r.slug}`" class="ln gtag">{{ gameName(r.game) }}</RouterLink></td>
                <td class="kind">{{ kindName(s.kind) }}</td>
                <td class="num-r"><span v-for="r in s.items" :key="r.slug" class="ln">{{ r.as_of_period ?? '—' }}</span></td>
                <td v-if="hasBacktest" class="num-r"><span v-for="r in s.items" :key="r.slug" class="ln">{{ s.kind === 'backtest' ? retText(returns.data.value?.[r.slug], 'strategy') : '' }}</span></td>
                <td v-if="hasBacktest" class="num-r"><span v-for="r in s.items" :key="r.slug" class="ln">{{ s.kind === 'backtest' ? retText(returns.data.value?.[r.slug], 'random') : '' }}</span></td>
              </tr>
            </tbody>
          </table>
          <!-- 手機：每個系列一塊——標題（最多 2 行），下面每個彩種一行；只有回測才顯示數字 -->
          <ul class="rep-m">
            <li v-for="s in rows" :key="s.key">
              <RouterLink :to="`/reports/${s.items[0].slug}`" class="clamp t" :title="s.title">{{ s.title }}</RouterLink>
              <!-- 非回測：兩個彩種放同一行 -->
              <p v-if="s.kind !== 'backtest'" class="g">
                <span v-for="r in s.items" :key="r.slug" class="gi">
                  <RouterLink :to="`/reports/${r.slug}`" class="gtag">{{ gameName(r.game) }}</RouterLink>
                  <span class="muted">截至 <span class="num">{{ r.as_of_period ?? '—' }}</span></span>
                </span>
              </p>
              <p v-for="r in (s.kind === 'backtest' ? s.items : [])" :key="r.slug" class="g">
                <RouterLink :to="`/reports/${r.slug}`" class="gtag">{{ gameName(r.game) }}</RouterLink>
                <span class="muted">截至 <span class="num">{{ r.as_of_period ?? '—' }}</span></span>
                <span v-if="s.kind === 'backtest'" class="ret">
                  固定獎回收率 <span class="num">{{ retText(returns.data.value?.[r.slug], 'strategy') }}</span>
                  <span class="muted">（隨機中位數 <span class="num">{{ retText(returns.data.value?.[r.slug], 'random') }}</span>）</span>
                </span>
              </p>
            </li>
          </ul>
          <p class="sheet-foot">
            <template v-if="hasBacktest">固定獎回收率＝歷史回測裡固定獎項拿回的獎金 ÷ 花費（100% 代表拿回的和花的一樣多），不算頭獎這類很少開出的大獎（一筆就能左右結果），含大獎的報酬率在報表裡；隨機中位數是那份回測裡 {{ runsText }} 組電腦隨機選號的中位數（策略排行榜用 1,000 組，數字會略有不同）。</template>
            開獎為隨機，統計不能預測中獎。
          </p>
        </div>
      </StateView>
    </section>
  </div>
</template>

<style scoped>
.home { display: flex; flex-direction: column; gap: var(--space-xl); }
.draws { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--col-gap); align-items: start; }
.none-title { font-size: var(--text-xl); margin-bottom: var(--space-xs); }
.all { font: 500 var(--text-sm)/1 var(--font-display); white-space: nowrap; display: inline-flex; align-items: center; }

.reports .section-head { border-bottom: 0; margin-bottom: var(--space-2xs); }
.rep td { vertical-align: top; }
.rep td.title { width: 40%; }
.rep td.title a { font-size: var(--text-base); }
.rep td.game, .rep td.kind { white-space: nowrap; }
.rep td.num-r { color: var(--c-ink); }
.rep .ln { display: block; white-space: nowrap; line-height: 1.6; min-height: 1.6em; }
/* 標題最多 2 行，多的用 … */
.clamp { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; overflow-wrap: anywhere; }
.gtag { font: 500 var(--text-sm)/1.6 var(--font-display); }

.rep-m { display: none; list-style: none; margin: 0; padding: 0; }
.rep-m > li { padding: var(--space-sm) 0; border-top: var(--rule-hair) solid var(--c-rule); }
.rep-m > li:first-child { border-top: 0; padding-top: var(--space-2xs); }
.rep-m .t { font: 600 var(--text-base)/1.45 var(--font-display); margin-bottom: var(--space-2xs); }
.rep-m .g { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 var(--space-sm); font-size: var(--text-sm); line-height: 1.7; }
.rep-m .gtag { display: inline-flex; align-items: center; min-height: 32px; }
.rep-m .ret { white-space: normal; }
.rep-m .gi { display: inline-flex; align-items: baseline; gap: var(--space-xs); margin-right: var(--space-md); }
.rep-m .num { white-space: nowrap; }

@media (pointer: coarse) {
  .all { min-height: 44px; }
  .rep-m .gtag { min-height: 44px; min-width: 44px; }
}

@media (max-width: 60rem) {
  .draws { grid-template-columns: minmax(0, 1fr); }
  .cell { order: var(--o, 0); }
}

/* 手機：表格換成清單（.rep-m），不需要橫向捲動 */
@media (max-width: 40rem) {
  .rep { display: none; }
  .rep-m { display: block; }
}
</style>
