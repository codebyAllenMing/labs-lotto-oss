<script setup lang="ts">
// 模擬選號：沒有真的購買彩券。每期開獎前，各方法自動產生 5 注測試組合（加上使用者自己挑的），寫入後就不改；
// 開獎後用實際號碼和實際獎金對獎。每個方法每期一張注單（單號例如 S115000095-GBM），使用者每次加的一張（-U1、-U2…）。
// 資料：GET /api/sim?game=（契約：db/d1/API.md）。彩種和全站共用（useGame），網址可帶 ?game=。
// 兩種模式：
// - 公開（/sim）：待開獎那批只顯示「已產生」的承諾（期別、注數、產生時間、SHA-256），號碼開獎後才公開；沒有站主自己的注單。
// - 站主（/me/sim，MeSimPage 傳 full）：GET /api/private/sim，含待開獎的號碼和自己挑的注單。
// 區塊：下一期的測試組合 → 累計損益（折線）→ 各方法成績（表）→ 對獎紀錄（每期可收合）→ 注單紀錄（點一列展開）。
// 紅線（README）：不寫成建議購買的號碼；每一組都標成「○○方法的測試組合」；頁首固定註明沒有真的購買彩券、開獎為隨機。
// 下一期的每個方法下面附上同一方法的往前驗證成績（最新發布的 ml_predict 報表 score_main：前 6 名平均命中 vs 理論 vs 隨機 5%–95%），
// 方法用名稱對應（sim.py 的 METHODS 和 ml_predict.py 的 METHODS 名稱相同）；電腦隨機（對照組）和自己挑的沒有。
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useMediaQuery } from '@vueuse/core'
import { api, privateApi, GAMES, type GameCode } from '../api'
import type { DataChart, Dataset, PrivateSimResponse, SimOrder, SimOrderStatus, SimTicket } from '../../functions/api/types'
import { useAsync } from '../composables/useAsync'
import { useGame } from '../composables/useGame'
import { EXTRA_LABEL, gameName, num, weekday } from '../format'
import GameSwitch from '../components/GameSwitch.vue'
import StateView from '../components/StateView.vue'
import DrawBalls from '../components/DrawBalls.vue'
import AppIcon from '../components/AppIcon.vue'
import TicketBalls from '../components/sim/TicketBalls.vue'
import ReportChart from '../components/report/ReportChart.vue'
import DatasetTable from '../components/report/DatasetTable.vue'
import { parseSlug } from '../components/report/reportCatalog'

const NOTICE = '沒有真的購買彩券，只用來測試各方法的結果。開獎為隨機，統計不能預測中獎。'

const props = withDefaults(defineProps<{ full?: boolean }>(), { full: false })

// ---------- 彩種：全站共用；網址 ?game= 優先 ----------
const route = useRoute()
const routeName = route.name
const router = useRouter()
const { game } = useGame()
const q = Array.isArray(route.query.game) ? route.query.game[0] : route.query.game
if (typeof q === 'string' && (GAMES as readonly string[]).includes(q)) game.value = q as GameCode
watch(game, (g) => {
  if (route.name === routeName && route.query.game !== g) router.replace({ query: { ...route.query, game: g } })
}, { immediate: true })

// 公開版補上 open: null，兩種模式用同一個型別
const sim = useAsync<PrivateSimResponse>(
  () => (props.full ? privateApi.sim(game.value) : api.sim(game.value).then((r) => ({ ...r, open: null }))),
  [game],
)
const d = computed(() => sim.data.value)
const isEmpty = computed(() => !!d.value && !d.value.open && !d.value.pending && !d.value.orders.length && !d.value.history.length)
// 還沒有任何對獎結果：累計損益、各方法成績、對獎紀錄合成一則說明
const noResults = computed(() => !!d.value && !d.value.curve.length && !d.value.methods.length && !d.value.history.length)

// ---------- 往前驗證成績（最新發布的 ml_predict） ----------
type Walk = { hits: number; theory: number; lo: number; hi: number; verdict: string; draws: number }
// 只有站主模式會顯示下一期的號碼，也只有那時需要（公開模式不抓）
const walk = useAsync(async () => {
  if (!props.full) return null
  const list = await api.reports(game.value)
  const ml = list
    .filter((r) => { const p = parseSlug(r.slug); return p.strategy === 'ml_predict' && !p.suffix })
    .sort((a, b) => (b.as_of_period ?? 0) - (a.as_of_period ?? 0))[0]
  if (!ml) return null
  const rep = await api.report(ml.slug)
  const ds = rep.datasets.score_main
  if (!ds) return null
  const ci = (n: string) => ds.columns.indexOf(n)
  const n = (v: unknown) => (typeof v === 'number' ? v : Number.NaN)
  const rows = new Map<string, Walk>()
  for (const r of ds.rows) {
    rows.set(String(r[ci('方法')]), {
      hits: n(r[ci('平均命中數')]), theory: n(r[ci('理論')]), lo: n(r[ci('隨機 5%')]), hi: n(r[ci('隨機 95%')]),
      verdict: String(r[ci('結論')] ?? ''), draws: n(r[ci('驗證期數')]),
    })
  }
  return { slug: ml.slug, asOf: ml.as_of_period, rows }
}, [game])
const walkOf = (methodName: string) => walk.data.value?.rows.get(methodName) ?? null
const f3 = (v: number) => (Number.isFinite(v) ? v.toFixed(3) : '—')

// ---------- 共用 ----------
const STATUS_LABEL: Record<SimOrderStatus, string> = { open: '待開獎', settled: '已對獎', cancelled: '已取消' }
const blockTitle = (method: string, methodName: string) => (method === 'user' ? '我自己挑的測試組合' : `${methodName}方法的測試組合`)
const tpe = new Intl.DateTimeFormat('zh-TW', {
  timeZone: 'Asia/Taipei', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
/** ISO 時間 → 台北時間「YYYY-MM-DD HH:mm」。 */
function taipei(iso: string | null | undefined): string {
  if (!iso) return '—'
  const t = new Date(iso)
  if (Number.isNaN(t.getTime())) return iso
  const p = Object.fromEntries(tpe.formatToParts(t).map((x) => [x.type, x.value]))
  return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}`
}
const signedNum = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${num(Math.abs(v))}`
const signed = (v: number) => `${signedNum(v)} 元`
/** 一注的對獎結果：「中 3＋第二區・普獎・100 元」。 */
function result(t: SimTicket): string {
  if (t.main_hits === null) return ''
  const ex = t.extra_hit ? `＋${EXTRA_LABEL[game.value]}` : ''
  const prize = t.prize ? `・${num(t.prize)} 元` : ''
  return `中 ${t.main_hits}${ex}・${t.tier_name ?? '—'}${prize}`
}

type Group = { order_no: string; method: string; method_name: string; note: string | null; tickets: SimTicket[] }
function groupByOrder(ts: SimTicket[]): Group[] {
  const m = new Map<string, Group>()
  for (const t of ts) {
    let g = m.get(t.order_no)
    if (!g) m.set(t.order_no, (g = { order_no: t.order_no, method: t.method, method_name: t.method_name, note: t.note, tickets: [] }))
    g.tickets.push(t)
  }
  return [...m.values()]
}

// ---------- 下一期的測試組合 ----------
/** 報表連結：站主模式連到站主版（有下一期輸出），公開模式連公開版。 */
const reportPath = (slug: string) => (props.full ? `/me/reports/${slug}` : `/reports/${slug}`)
const openGroups = computed(() => groupByOrder(d.value?.open?.tickets ?? []))
const openCreated = computed(() => {
  // 記錄時間：自動產生的那批（自己挑的可能晚一點才加）
  const all = d.value?.open?.tickets ?? []
  const auto = all.filter((t) => t.method !== 'user')
  const ts = (auto.length ? auto : all).map((t) => t.created_at).sort()
  return ts.length ? taipei(ts[0]) : '—'
})

// ---------- 累計損益 ----------
type LineStyle = { color: string; width: number; type?: string | number[]; opacity?: number }
const LINE: Record<string, LineStyle> = {
  gbm: { color: 'token:accent', width: 2 },
  logreg: { color: 'token:ink', width: 1.5 },
  decay: { color: 'token:muted', width: 1.5, type: 'dotted' },
  hot: { color: 'token:muted', width: 1.5, type: 'dashed' },
  random: { color: 'token:muted', width: 4, opacity: 0.35 },
  user: { color: 'token:accent2', width: 1.5, type: 'dashed' },
}
// 圖例用短名稱（手機上一行放得下兩、三個）；完整名稱在下面的成績表
const narrow = useMediaQuery('(max-width: 40rem)')
const tiny = useMediaQuery('(max-width: 22.5rem)')
const SHORT: Record<string, string> = { gbm: '梯度提升', logreg: '邏輯迴歸', decay: '近期加權', hot: '熱號', random: '電腦隨機（對照組）', user: '我自己挑的' }
const curveChart = computed<{ chart: DataChart; ds: Dataset } | null>(() => {
  const v = d.value
  if (!v || !v.curve.length) return null
  const ms = v.methods
  const columns = ['period', 'draw_date', ...ms.map((m) => m.method), 'expected']
  const rows = v.curve.map((p) => columns.map((c) => (c === 'period' ? String(p.period) : p[c] ?? null)))
  const few = rows.length <= 40
  const series = [
    ...ms.map((m) => {
      const s = LINE[m.method] ?? { color: 'token:muted', width: 1.5 }
      return {
        type: 'line', name: SHORT[m.method] ?? m.method_name, encode: { x: 'period', y: m.method }, showSymbol: few, symbolSize: 5,
        z: m.method === 'gbm' ? 5 : 2, itemStyle: { color: s.color },
        lineStyle: { width: s.width, ...(s.type ? { type: s.type } : {}), ...(s.opacity ? { opacity: s.opacity } : {}) },
      }
    }),
    {
      type: 'line', name: '理論期望', encode: { x: 'period', y: 'expected' }, showSymbol: false,
      itemStyle: { color: 'token:ink2' }, lineStyle: { width: 1, type: [2, 4] },
    },
  ]
  const chart: DataChart = {
    title: '累計損益',
    dataset: 'curve',
    option: {
      legend: {},
      tooltip: { trigger: 'axis' },
      // 繪圖區自己留圖例的高度（自動估算在窄螢幕少算一行，會蓋到最上面的刻度）
      grid: {
        left: 8, right: narrow.value ? 12 : 20, top: (narrow.value ? (tiny.value ? 4 : 3) : 1) * 24 + 16,
        bottom: narrow.value && rows.length > 30 ? 56 : 8, outerBoundsMode: 'same', outerBoundsContain: 'axisLabel',
      },
      xAxis: { type: 'category' },
      yAxis: { type: 'value' },
      series,
    },
    height: 380,
    heightCompact: 300,
  }
  return { chart, ds: { columns, rows } }
})

// ---------- 各方法成績 ----------
const summary = computed<Dataset | null>(() => {
  const v = d.value
  if (!v || !v.methods.length) return null
  return {
    columns: ['方法', '注數', '花費（元）', '獎金（元）', '損益（元）', '回收率（%）', '中獎注數', '理論期望獎金（元）', '各獎項'],
    rows: v.methods.map((m) => [
      m.method_name, m.tickets, m.cost, m.prize, m.net,
      m.return_pct === null ? null : Math.round(m.return_pct * 10) / 10,
      m.wins, Math.round(m.expected_prize),
      Object.entries(m.by_tier).filter(([k]) => k !== '沒中').map(([k, n]) => `${k} ${n}`).join('、') || '—',
    ]),
  }
})

// ---------- 對獎紀錄 ----------
const history = computed(() =>
  (d.value?.history ?? []).map((h) => ({
    ...h,
    groups: groupByOrder(h.tickets).map((g) => {
      const prize = g.tickets.reduce((s, t) => s + (t.prize ?? 0), 0)
      return { ...g, prize, net: prize - g.tickets.length * (d.value?.cost_per_ticket ?? 0) }
    }),
  })),
)
const drawOf = computed(() => new Map((d.value?.history ?? []).map((h) => [h.period, { numbers: h.numbers, extra: h.extra }])))
const openDraw = ref<Set<number>>(new Set())
watch(d, (v) => { openDraw.value = new Set(v?.history.length ? [v.history[0].period] : []) })
function toggleDraw(p: number, e: Event) {
  const s = new Set(openDraw.value)
  if ((e.target as HTMLDetailsElement).open) s.add(p)
  else s.delete(p)
  openDraw.value = s
}

// ---------- 注單紀錄 ----------
const expanded = ref<Set<string>>(new Set())
function toggleOrder(no: string) {
  const s = new Set(expanded.value)
  if (s.has(no)) s.delete(no)
  else s.add(no)
  expanded.value = s
}
const ORDERS_SHOWN = 15
const showAllOrders = ref(false)
watch(game, () => { showAllOrders.value = false })
const shownOrders = computed(() => {
  const os = d.value?.orders ?? []
  return showAllOrders.value ? os : os.slice(0, ORDERS_SHOWN)
})
const orderNet = (o: SimOrder) => (o.status === 'settled' && o.prize !== null ? o.prize - o.cost : null)
const domId = (no: string) => `order-${no.replace(/[^A-Za-z0-9-]/g, '')}`
</script>

<template>
  <div class="sim">
    <header class="page-head">
      <div class="head-text">
        <h1>模擬選號</h1>
        <p class="notice">{{ NOTICE }}</p>
        <p v-if="full" class="owner-line small">
          <span class="owner-what">站主專區：含待開獎的測試組合和自己挑的注單。</span>
          <RouterLink to="/me">回站主專區</RouterLink>・<RouterLink :to="{ path: '/sim', query: { game } }">看公開版</RouterLink>
        </p>
      </div>
      <GameSwitch />
    </header>

    <StateView :loading="sim.loading.value && !d" :error="sim.error.value">
      <div v-if="d" class="blocks" :aria-busy="sim.loading.value">
        <p v-if="isEmpty" class="empty">
          {{ gameName(game) }}還沒有測試組合。下一期開獎前會自動產生各方法的測試組合，開獎後自動對獎。
        </p>

        <!-- 下一期的測試組合 -->
        <section class="sheet" aria-labelledby="sim-open">
          <header class="sheet-head">
            <h2 id="sim-open">下一期的測試組合</h2>
            <span v-if="d.open" class="muted small">
              截至第 <span class="num">{{ d.open.as_of_period }}</span> 期產生，記錄時間 <span class="num">{{ openCreated }}</span>
            </span>
          </header>
          <!-- 公開模式：只給承諾（已產生、幾注、何時、雜湊），號碼開獎後才公開 -->
          <div v-if="!full && d.pending" class="pending">
            <p class="pending-line">
              第 <span class="num">{{ d.pending.as_of_period }}</span> 期之後下一期的 <span class="num">{{ d.pending.tickets }}</span> 注已在
              <span class="num">{{ taipei(d.pending.generatedAt) }}</span> 產生，開獎後公開。
            </p>
            <p class="lead">截至第 <span class="num">{{ d.pending.as_of_period }}</span> 期的資料產生，產生後不會再改；開獎後自動對獎，號碼和結果一起出現在下面的對獎紀錄。</p>
            <p v-if="d.pending.hash" class="hash xs">
              <span class="muted">注單內容的 SHA-256</span>
              <code class="num">{{ d.pending.hash }}</code>
            </p>
            <p v-if="d.pending.hash" class="sheet-foot">開獎後可以用公開的注單重算這串雜湊，確認號碼是開獎前就產生、之後沒改過。</p>
          </div>
          <template v-else-if="full && d.open">
            <p class="lead">開獎後自動對獎；組合產生後不會再改。每注 <span class="num">{{ d.cost_per_ticket }}</span> 元（只是記帳，沒有真的花錢）。</p>
            <div class="order-grid">
              <section v-for="g in openGroups" :key="g.order_no" class="order-block" :aria-label="blockTitle(g.method, g.method_name)">
                <h3 class="block-title">{{ blockTitle(g.method, g.method_name) }}</h3>
                <p class="block-meta">
                  單號 <span class="num">{{ g.order_no }}</span>・<span class="num">{{ g.tickets.length }}</span> 注
                  <template v-if="g.note">・{{ g.note }}</template>
                </p>
                <ol class="tickets">
                  <li v-for="t in g.tickets" :key="t.id" class="ticket-row">
                    <span class="tno num">{{ t.ticket_no }}</span>
                    <TicketBalls :game="game" :numbers="t.numbers" :extra="t.extra" />
                  </li>
                </ol>
                <!-- 同一方法的往前驗證成績（README 紅線：方法的輸出旁邊一定附上驗證成績） -->
                <div v-if="g.method !== 'user' && g.method !== 'random'" class="walk">
                  <template v-if="walkOf(g.method_name)">
                    <template v-for="w in [walkOf(g.method_name)!]" :key="g.order_no">
                      <p class="walk-line">
                        往前驗證（<span class="num">{{ num(w.draws) }}</span> 期）第一區前 6 名平均命中
                        <span class="num strong">{{ f3(w.hits) }}</span> 個・理論 <span class="num">{{ f3(w.theory) }}</span>・電腦亂選 5%–95%
                        <span class="num">{{ f3(w.lo) }}–{{ f3(w.hi) }}</span>
                      </p>
                      <p class="walk-line">
                        <span class="verdict">{{ w.verdict }}</span>・<RouterLink :to="reportPath(walk.data.value!.slug)" class="walk-link">看驗證報表（截至 <span class="num">{{ walk.data.value!.asOf }}</span>）</RouterLink>
                      </p>
                    </template>
                  </template>
                  <p v-else-if="walk.loading.value" class="walk-line muted">往前驗證成績載入中…</p>
                  <p v-else class="walk-line muted">往前驗證成績暫時取不到，見「下一期預測」報表。</p>
                </div>
                <p v-else-if="g.method === 'random'" class="walk walk-line muted">對照組：每注都是電腦隨機選號，沒有預測，也沒有驗證成績。</p>
              </section>
            </div>
            <p v-if="game === 'super638'" class="sheet-foot">直線右邊是第二區（01–08，獨立號碼池）。</p>
          </template>
          <p v-else class="quiet">目前沒有待開獎的測試組合。下一期開獎前會自動產生。</p>
        </section>

        <!-- 還沒有對獎結果：一則說明代替三個空區塊 -->
        <section v-if="noResults" class="sheet" aria-labelledby="sim-results">
          <header class="sheet-head"><h2 id="sim-results">成績</h2></header>
          <p class="quiet">第一期開獎後，這裡會出現累計損益、各方法成績和對獎紀錄。</p>
        </section>

        <template v-else>
        <!-- 累計損益 -->
        <section class="sheet" aria-labelledby="sim-curve">
          <header class="sheet-head"><h2 id="sim-curve">累計損益</h2></header>
          <template v-if="curveChart">
            <div class="chart-box"><ReportChart :chart="curveChart.chart" :dataset="curveChart.ds" /></div>
            <p class="sheet-foot">
              單位：元。每條線是一個方法每期 5 注的累計損益（獎金 − 花費）。理論期望是同樣 5 注、每期照理論機率和那期實際獎金算出的平均結果。
              中一次大獎會讓線突然跳高，不代表方法比較準。
            </p>
          </template>
          <p v-else class="quiet">第一期開獎後才會有結果。</p>
        </section>

        <!-- 各方法成績 -->
        <section class="sheet" aria-labelledby="sim-methods">
          <header class="sheet-head"><h2 id="sim-methods">各方法成績</h2></header>
          <template v-if="summary">
            <DatasetTable :dataset="summary" stack />
            <p class="sheet-foot">只算已對獎的注單，已取消的不算。回收率 = 獎金 ÷ 花費；理論期望獎金是照理論機率算出的平均獎金，拿來和實際獎金對照。</p>
          </template>
          <p v-else class="quiet">第一期開獎後才會有結果。</p>
        </section>

        <!-- 對獎紀錄 -->
        <section class="sheet" aria-labelledby="sim-history">
          <header class="sheet-head">
            <h2 id="sim-history">對獎紀錄</h2>
            <span v-if="history.length" class="muted small">最近 <span class="num">{{ history.length }}</span> 期</span>
          </header>
          <p v-if="!history.length" class="quiet">第一期開獎後才會有結果。</p>
          <details
            v-for="h in history" :key="h.period" class="draw" :open="openDraw.has(h.period)"
            @toggle="toggleDraw(h.period, $event)"
          >
            <summary>
              <span class="draw-head">
                <span class="draw-period">第 <span class="num">{{ h.period }}</span> 期</span>
                <span class="muted small num">{{ h.draw_date }}（{{ weekday(h.draw_date) }}）</span>
              </span>
              <DrawBalls :game="game" :numbers="h.numbers" :extra="h.extra" size="sm" :label="false" />
              <AppIcon name="chevron" class="chev" />
            </summary>
            <div class="draw-body">
              <section v-for="g in h.groups" :key="g.order_no" class="result-group">
                <header class="rg-head">
                  <h3 class="block-title">{{ blockTitle(g.method, g.method_name) }}</h3>
                  <span class="muted xs">
                    單號 <span class="num">{{ g.order_no }}</span>・獎金 <span class="num">{{ num(g.prize) }}</span> 元・損益
                    <span class="num" :class="{ pos: g.net > 0 }">{{ signed(g.net) }}</span>
                  </span>
                </header>
                <ol class="tickets">
                  <li v-for="t in g.tickets" :key="t.id" class="ticket-row">
                    <span class="tno num">{{ t.ticket_no }}</span>
                    <TicketBalls :game="game" :numbers="t.numbers" :extra="t.extra" :draw="h" />
                    <span class="res" :class="{ win: (t.tier ?? 0) > 0 }">{{ result(t) }}</span>
                  </li>
                </ol>
              </section>
            </div>
          </details>
          <p v-if="history.length" class="sheet-foot">
            墨色實心是中的號碼<template v-if="game === 'super638'">；第二區中了是洋紅實心，沒中是洋紅框</template><template v-else>；洋紅粗框是特別號</template>。
          </p>
        </section>
        </template>

        <!-- 注單紀錄 -->
        <section class="sheet" aria-labelledby="sim-orders">
          <header class="sheet-head">
            <h2 id="sim-orders">注單紀錄</h2>
            <span v-if="d.orders.length" class="muted small">最近 <span class="num">{{ d.orders.length }}</span> 張（最多列 50 張<template v-if="!full">，只列已對獎的</template>）</span>
          </header>
          <p v-if="!d.orders.length" class="quiet">還沒有注單。</p>
          <table v-else class="plain orders">
            <thead>
              <tr>
                <th scope="col">單號</th>
                <th scope="col">方法</th>
                <th scope="col">截至期別 → 對獎期別</th>
                <th scope="col" class="num-r">注數</th>
                <th scope="col" class="num-r">金額</th>
                <th scope="col">狀態</th>
                <th scope="col" class="num-r">獎金</th>
                <th scope="col" class="num-r">損益</th>
              </tr>
            </thead>
            <tbody v-for="o in shownOrders" :key="o.order_no" :class="{ cancelled: o.status === 'cancelled', on: expanded.has(o.order_no) }">
              <tr class="order-row">
                <td data-label="單號" class="no-cell">
                  <button
                    type="button" class="toggle" :aria-expanded="expanded.has(o.order_no)" :aria-controls="domId(o.order_no)"
                    @click="toggleOrder(o.order_no)"
                  >
                    <AppIcon name="chevron" class="chev" /><span class="num">{{ o.order_no }}</span>
                  </button>
                </td>
                <td data-label="方法"><span>{{ o.method === 'user' ? '我自己挑的' : o.method_name }}<span v-if="o.note" class="note-inline">（{{ o.note }}）</span></span></td>
                <td data-label="期別" class="num">{{ o.as_of_period }} → {{ o.target_period ?? '下一期' }}</td>
                <td data-label="注數" class="num-r">{{ o.tickets }}</td>
                <td data-label="金額" class="num-r">{{ num(o.cost) }}</td>
                <td data-label="狀態"><span class="status" :class="o.status">{{ STATUS_LABEL[o.status] }}</span></td>
                <td data-label="獎金" class="num-r">{{ o.status === 'settled' ? num(o.prize) : '—' }}</td>
                <td data-label="損益" class="num-r" :class="{ pos: (orderNet(o) ?? 0) > 0 }">{{ orderNet(o) === null ? '—' : signedNum(orderNet(o)!) }}</td>
              </tr>
              <tr v-if="expanded.has(o.order_no)" :id="domId(o.order_no)" class="detail-row">
                <td colspan="8">
                  <p class="detail-meta muted xs">
                    {{ blockTitle(o.method, o.method_name) }}・建立 <span class="num">{{ taipei(o.created_at) }}</span>
                    <template v-if="o.settled_at">・對獎 <span class="num">{{ taipei(o.settled_at) }}</span></template>
                    <template v-if="o.status === 'settled' && o.expected_prize !== null">・理論期望獎金 <span class="num">{{ num(Math.round(o.expected_prize)) }}</span> 元</template>
                  </p>
                  <ol class="tickets">
                    <li v-for="t in o.items" :key="t.id" class="ticket-row">
                      <span class="tno num">{{ t.ticket_no }}</span>
                      <TicketBalls
                        :game="game" :numbers="t.numbers" :extra="t.extra"
                        :draw="o.status === 'settled' && o.target_period !== null ? drawOf.get(o.target_period) : null"
                      />
                      <span class="res" :class="{ win: (t.tier ?? 0) > 0 }">{{ o.status === 'settled' ? result(t) : '' }}</span>
                    </li>
                  </ol>
                </td>
              </tr>
            </tbody>
          </table>
          <button v-if="d.orders.length > ORDERS_SHOWN" type="button" class="btn more" @click="showAllOrders = !showAllOrders">
            {{ showAllOrders ? `只看最近 ${ORDERS_SHOWN} 張` : `顯示最近 ${d.orders.length} 張` }}
          </button>
          <p v-if="d.orders.length" class="sheet-foot">
            點單號展開這張注單的每一注。<template v-if="full">自己挑的注單在開獎日 20:00 前可以取消，取消後保留紀錄、不算進成績。</template>金額是每注 <span class="num">{{ d.cost_per_ticket }}</span> 元記帳，沒有真的花錢。
          </p>
        </section>

        <p class="foot">{{ NOTICE }} 這裡的組合只是各方法的輸出，用來和電腦隨機選號、理論期望對照。</p>
      </div>
    </StateView>
  </div>
</template>

<style scoped>
.page-head { align-items: end; }
.head-text { min-width: 0; flex: 1 1 28rem; }
.page-head .notice { margin-top: var(--space-xs); color: var(--c-ink-2); font-size: var(--text-base); max-width: 48ch; }
.blocks { display: flex; flex-direction: column; gap: var(--space-xl); margin-top: var(--space-lg); min-width: 0; }
.empty { padding: var(--space-sm) 0; color: var(--c-ink-2); border-bottom: var(--rule-hair) solid var(--c-rule); }
.quiet { color: var(--c-muted); padding: var(--space-sm) 0; }
.owner-line { margin-top: var(--space-2xs); color: var(--c-muted); }
.owner-what { display: block; }
.owner-line a { display: inline-flex; align-items: center; min-height: 32px; }
@media (pointer: coarse) { .owner-line a { min-height: 44px; } }
/* 公開模式的承諾：一行重點，雜湊用等寬字、可斷行 */
.pending-line { font: 500 var(--text-lg)/1.5 var(--font-display); color: var(--c-ink); margin-bottom: var(--space-xs); text-wrap: pretty; }
.pending-line .num { white-space: nowrap; }
.hash { display: flex; flex-direction: column; gap: 2px; max-width: 100%; }
.hash code { overflow-wrap: anywhere; word-break: break-all; color: var(--c-ink-2); }
.lead { color: var(--c-ink-2); font-size: var(--text-sm); margin-bottom: var(--space-md); }

/* 下一期：每個方法一塊（不是卡片：只靠上緣 1px 細線分開） */
.order-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(19rem, 1fr)); gap: var(--space-lg) var(--space-xl); }
.order-block { min-width: 0; border-top: var(--rule-hair) solid var(--c-rule-2); padding-top: var(--space-xs); }
.block-title { font-size: var(--text-base); }
.block-meta { color: var(--c-muted); font-size: var(--text-xs); margin: 2px 0 var(--space-xs); }
/* 往前驗證成績：方塊底下一段小字，細線隔開 */
.walk { margin-top: var(--space-xs); padding-top: var(--space-xs); border-top: var(--rule-hair) dashed var(--c-rule); }
.walk-line { font-size: var(--text-xs); line-height: 1.6; color: var(--c-ink-2); }
.walk-line .num { white-space: nowrap; }
.walk-line .strong { color: var(--c-ink); font-weight: 600; }
.walk-line .verdict { color: var(--c-ink); font-weight: 500; }
.walk-link { display: inline-flex; align-items: center; min-height: 32px; }
@media (pointer: coarse) { .walk-link { min-height: 44px; } }

.tickets { list-style: none; margin: 0; padding: 0; }
.ticket-row { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-2xs) var(--space-sm); padding: 4px 0; }
.ticket-row + .ticket-row { border-top: var(--rule-hair) solid var(--c-rule); }
.tno { width: 1.2em; color: var(--c-muted); font-size: var(--text-xs); text-align: right; flex: none; }
.res { color: var(--c-muted); font-size: var(--text-xs); white-space: nowrap; }
.res.win, .pos { color: var(--c-ink); font-weight: 500; }

.chart-box { --chart-h: 380px; }

/* 對獎紀錄：每期一個可收合的段落 */
.draw { border-top: var(--rule-hair) solid var(--c-rule); }
.draw:first-of-type { border-top: 0; }
.draw summary {
  list-style: none; cursor: pointer; display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-xs) var(--space-md);
  min-height: 48px; padding: var(--space-xs) 0;
}
.draw summary::-webkit-details-marker { display: none; }
.draw-head { display: inline-flex; align-items: baseline; gap: var(--space-sm); white-space: nowrap; }
.draw-period { font: 600 var(--text-base)/1.2 var(--font-display); color: var(--c-ink); }
.chev { margin-left: auto; color: var(--c-muted); transition: transform 120ms ease; flex: none; }
.draw[open] > summary .chev { transform: rotate(180deg); }
@media (hover: hover) { .draw summary:hover .draw-period { text-decoration: underline; text-decoration-color: var(--c-accent); } }
.draw-body {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(26rem, 1fr)); gap: var(--space-md) var(--space-xl);
  padding: var(--space-2xs) 0 var(--space-md);
}
.result-group { min-width: 0; border-top: var(--rule-hair) solid var(--c-rule-2); padding-top: var(--space-xs); }
.rg-head .num { white-space: nowrap; }
.rg-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 2px var(--space-sm); margin-bottom: 2px; }

/* 注單紀錄 */
.orders td { vertical-align: baseline; }
.orders tbody.on .order-row td { background: var(--c-paper-2); }
.orders tbody.cancelled .order-row td { color: var(--c-muted); }
.orders tbody.cancelled .order-row td .num { text-decoration: line-through; text-decoration-color: var(--c-muted); }
.toggle {
  appearance: none; border: 0; background: transparent; padding: 0; margin: 0; cursor: pointer; color: var(--c-ink);
  display: inline-flex; align-items: center; gap: 6px; min-height: 32px; white-space: nowrap; font: inherit;
}
.toggle .chev { margin-left: 0; }
.toggle[aria-expanded='true'] .chev { transform: rotate(180deg); }
@media (hover: hover) { .toggle:hover .num { text-decoration: underline; text-decoration-color: var(--c-accent); } }
.note-inline { color: var(--c-muted); }
.status { white-space: nowrap; }
.status.open { color: var(--c-ink); }
.status.settled { color: var(--c-ink-2); }
.status.cancelled { color: var(--c-muted); }
.detail-row td { border-top: 0; background: var(--c-paper-2); padding: var(--space-2xs) var(--space-sm) var(--space-sm); }
.more { margin-top: var(--space-sm); }
.detail-meta { margin-bottom: var(--space-2xs); }

.foot { padding-top: var(--space-xs); border-top: var(--rule-hair) solid var(--c-rule); color: var(--c-muted); font-size: var(--text-xs); max-width: 80ch; }

@media (max-width: 60rem) {
  .chart-box { --chart-h: 340px; }
  .draw-body { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 40rem) {
  .blocks { gap: var(--space-lg); }
  .page-head .notice { font-size: var(--text-sm); }
  .lead { font-size: var(--text-base); line-height: 1.7; }
  .foot { font-size: var(--text-sm); line-height: 1.6; }
  .walk-line { font-size: var(--text-sm); }
  .order-grid { grid-template-columns: minmax(0, 1fr); gap: var(--space-md); }
  .chart-box { --chart-h: 300px; }
  /* 注單：每張一塊（標籤＋數值），不整頁橫向捲動 */
  .orders, .orders tbody, .orders tr, .orders td { display: block; width: 100%; }
  .orders thead { display: none; }
  .orders tbody { border-top: var(--rule-hair) solid var(--c-rule); padding: var(--space-xs) 0; }
  .orders tbody:first-of-type { border-top: 0; }
  .orders .order-row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 2px var(--space-md); }
  .orders .order-row td { border: 0; padding: 0; display: flex; justify-content: space-between; align-items: baseline; gap: var(--space-xs); min-width: 0; text-align: right; }
  .orders .order-row td::before { content: attr(data-label); color: var(--c-muted); font: 400 var(--text-xs)/1.4 var(--font-body); white-space: nowrap; text-align: left; }
  .orders .order-row td.no-cell, .orders .order-row td[data-label='方法'], .orders .order-row td[data-label='期別'] { grid-column: 1 / -1; }
  .orders .order-row td.no-cell::before { content: none; }
  .orders .order-row td.no-cell { justify-content: flex-start; }
  .orders tbody.on .order-row td { background: transparent; }
  .detail-row td { margin-top: var(--space-xs); padding: var(--space-xs) var(--space-sm); }
  .toggle { min-height: 44px; font-weight: 500; }
}
@media (pointer: coarse) { .toggle { min-height: 44px; } }
</style>
