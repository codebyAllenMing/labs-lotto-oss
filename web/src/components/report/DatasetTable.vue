<script setup lang="ts">
// 報表的資料表（原生 table，Almanac：表頭下 2px、列間 1px、數字等寬靠右）。
// 排序：點表頭（升冪 → 降冪 → 原順序）；超過 pageSize 就分頁。
// 長表：先只顯示前 preview 列（預設 10；總列數不超過 preview+5 就不收合），按「顯示全部 N 列」才展開（展開後照原本的分頁）；preview=0 不收合（全螢幕）。
// 數字：每一欄用同樣的小數位數（該欄最多的位數，最多 4 位），一律靠右。
// slug 欄不顯示：改成把「簡稱／策略」那一格連到該報表。有「簡稱」時，手機上省略「策略」「參數」兩欄（簡稱已經含參數）。
// 手機：stack=true 且表不大（≤ 12 列、或有長文字欄且 ≤ 30 列；欄數 ≤ 12）改成一列一塊，每個欄位一行「標籤 … 數值」；
//   只有兩欄的表（指標／數值）每列就是一行，不重複「數值」表頭。
// 其餘的表在 .table-wrap 內橫向捲動：第一欄固定（第一欄是「排名」這種短數字時，連第二欄一起固定）；
//   放不下時右緣有淡出，表上方有「← 左右滑動看更多 →」。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useMediaQuery, useResizeObserver } from '@vueuse/core'
import type { Dataset } from '../../../functions/api/types'
import { num } from '../../format'
import { COLUMN_LABELS } from './reportData'

const props = defineProps<{ dataset?: Dataset; pageSize?: number; stack?: boolean; preview?: number }>()
const narrow = useMediaQuery('(max-width: 40rem)')

// 期別、種子這類數字是編號，不加千分位
const isId = (c: string) => c === 'period' || c === '期別' || c === '下一期' || c.endsWith('_period') || c === 'seed'
const MAX_DEC = 4
/** 四捨五入到 MAX_DEC 位之後實際需要的小數位數（22.399999999999977 → 1） */
function decimalsOf(v: number): number {
  if (!Number.isFinite(v) || Number.isInteger(v)) return 0
  const s = v.toFixed(MAX_DEC).replace(/0+$/, '')
  const i = s.indexOf('.')
  return i < 0 ? 0 : s.length - i - 1
}
const fmtCache = new Map<number, Intl.NumberFormat>()
function fmtDec(v: number, d: number): string {
  let f = fmtCache.get(d)
  if (!f) fmtCache.set(d, (f = new Intl.NumberFormat('zh-TW', { minimumFractionDigits: d, maximumFractionDigits: d })))
  return f.format(v)
}
// 看起來像數字的字串（+0.0%、1/22,085,448、2,191）也靠右
const NUMLIKE = /^[+\-−]?[\d,]+(\.\d+)?\s?%?$|^1\/[\d,]+$/
const DATELIKE = /^[\d\s:.\-/–]+$/

type Col = { key: string; j: number; title: string; numeric: boolean; right: boolean; digits: boolean; long: boolean; dec: number; id: boolean }
const allCols = computed<Col[]>(() => {
  const ds = props.dataset
  if (!ds) return []
  return ds.columns.map((c, j) => {
    const vals = ds.rows.map((r) => r[j]).filter((v) => v !== null && v !== undefined && v !== '')
    const numeric = vals.length > 0 && vals.every((v) => typeof v === 'number')
    const strs = vals.filter((v): v is string => typeof v === 'string')
    const numlike = !numeric && strs.length > 0 && strs.length === vals.length && strs.every((s) => NUMLIKE.test(s.trim()))
    const digits = numeric || numlike || (strs.length > 0 && strs.every((s) => DATELIKE.test(s)))
    const avg = strs.length ? strs.reduce((n, s) => n + s.length, 0) / strs.length : 0
    const long = !numeric && avg > 14
    const dec = numeric && !isId(c) ? Math.max(0, ...vals.map((v) => decimalsOf(v as number))) : 0
    return { key: c, j, title: COLUMN_LABELS[c] ?? c, numeric, right: numeric || numlike, digits, long, dec, id: isId(c) }
  })
})
const slugJ = computed(() => props.dataset?.columns.indexOf('slug') ?? -1)
const hasShort = computed(() => props.dataset?.columns.includes('簡稱') ?? false)
const columns = computed(() =>
  allCols.value.filter((c) => c.key !== 'slug' && !(narrow.value && hasShort.value && (c.key === '策略' || c.key === '參數'))),
)
// 哪一欄連到報表：簡稱 > 策略
const linkKey = computed(() => (slugJ.value < 0 ? null : hasShort.value ? '簡稱' : props.dataset?.columns.includes('策略') ? '策略' : null))
function slugOf(r: unknown[]): string | null {
  const s = slugJ.value >= 0 ? r[slugJ.value] : null
  return typeof s === 'string' && s ? s : null
}

const perRow = computed(() => ['metric', '指標', '項目'].includes(props.dataset?.columns[0] ?? ''))
function cell(c: Col, v: unknown): string {
  if (typeof v === 'boolean') return v ? '✓' : ''
  if (v === null || v === undefined) return '—'
  if (c.id) return String(v)
  // 整數一律不補小數；每列是不同指標的表（指標／metric 開頭）各格自己決定位數，否則用該欄位數
  if (typeof v === 'number') return fmtDec(v, Number.isInteger(v) ? 0 : perRow.value ? decimalsOf(v) : c.dec)
  return num(v)
}

// 固定在左邊的欄：第一欄；第一欄是排名這種短數字、第二欄是文字時連第二欄一起
const lead2 = computed(() => {
  const [a, b] = columns.value
  if (!a || !b || b.numeric) return false
  const ds = props.dataset
  const short = (ds?.rows ?? []).every((r) => String(r[a.j] ?? '').length <= 3)
  return a.numeric && short
})

const all = computed(() => props.dataset?.rows ?? [])
const sortable = computed(() => all.value.length > 10)
const sortCol = ref<number | null>(null)
const sortDir = ref<'asc' | 'desc'>('asc')
function toggleSort(j: number) {
  if (sortCol.value !== j) { sortCol.value = j; sortDir.value = 'asc' }
  else if (sortDir.value === 'asc') sortDir.value = 'desc'
  else sortCol.value = null
}
const ariaSort = (j: number) => (sortCol.value !== j ? 'none' : sortDir.value === 'asc' ? 'ascending' : 'descending')
const sorted = computed(() => {
  const j = sortCol.value
  if (j === null) return all.value
  const dir = sortDir.value === 'asc' ? 1 : -1
  return [...all.value].sort((a, b) => {
    const x = a[j], y = b[j]
    if (x === y) return 0
    if (x === null || x === undefined) return 1
    if (y === null || y === undefined) return -1
    if (typeof x === 'number' && typeof y === 'number') return (x - y) * dir
    return String(x).localeCompare(String(y), 'zh-TW', { numeric: true }) * dir
  })
})

const size = computed(() => Math.max(1, props.pageSize ?? 20))
const pages = computed(() => Math.max(1, Math.ceil(sorted.value.length / size.value)))
const page = ref(1)
const previewN = computed(() => Math.max(0, props.preview ?? 10))
const expanded = ref(false)
watch(() => props.dataset, () => (expanded.value = false))
// 只多幾列（≤ 5）就不收合，免得為了藏三列多一個按鈕
const collapsed = computed(() => !expanded.value && previewN.value > 0 && sorted.value.length > previewN.value + 5)
const paged = computed(() => !collapsed.value && sorted.value.length > size.value)
watch([() => props.dataset, size, sortCol, sortDir], () => (page.value = 1))
const shown = computed(() =>
  collapsed.value ? sorted.value.slice(0, previewN.value)
  : paged.value ? sorted.value.slice((page.value - 1) * size.value, page.value * size.value) : sorted.value,
)
const root = ref<HTMLElement | null>(null)
function collapse() {
  expanded.value = false
  // 收合後回到表格開頭，不會停在一大片空白
  const sheet = root.value?.closest('.sheet') as HTMLElement | null
  if (sheet && sheet.getBoundingClientRect().top < 0) sheet.scrollIntoView({ block: 'start' })
}
const from = computed(() => (page.value - 1) * size.value + 1)
const to = computed(() => Math.min(sorted.value.length, page.value * size.value))
function go(p: number) {
  if (Number.isFinite(p)) page.value = Math.min(pages.value, Math.max(1, Math.round(p)))
}
function onPageInput(e: Event) {
  const el = e.target as HTMLInputElement
  go(Number(el.value))
  el.value = String(page.value)
}

// 手機改成卡片：不大的表，或有長文字欄（說明、意思）的中型表
const stacked = computed(() => {
  if (!props.stack || !narrow.value) return false
  const n = all.value.length, k = columns.value.length
  if (k > 12) return false
  return n <= 12 || (n <= 30 && columns.value.some((c) => c.long))
})
// 長表頭大約排成兩、三行，不要擠成一欄兩個字
// 表頭拆成「名稱」＋「（單位）」：單位不從中間斷開；名稱 ≤ 7 字時欄寬至少放得下一行名稱
function splitTitle(t: string): { main: string; unit: string } {
  const m = /^(.+?)\s*([（(][^（()）]*[）)])$/.exec(t)
  return m ? { main: m[1], unit: m[2] } : { main: t, unit: '' }
}
const thMin = (t: string) => {
  const n = splitTitle(t).main.length
  return `${Math.min(8, Math.max(4.5, n <= 7 ? n + 1 : n * 0.5 + 1)).toFixed(1)}em`
}
const pairs = computed(() => columns.value.length === 2)
// 卡片裡標籤＋值超過約 22 個字（說明、統計量）就把值放到標籤下一行，靠左
const isLong = (s: string, label = '') => s.length > 8 && label.length + s.length > 22

// 橫向捲動：放不下時顯示提示和右緣淡出（捲到底就收掉淡出）
const wrap = ref<HTMLElement | null>(null)
const over = ref(false)
const atEnd = ref(true)
function measure() {
  const el = wrap.value
  if (!el) return
  const th = el.querySelector('th')
  if (th) el.style.setProperty('--lead0', `${th.offsetWidth}px`)
  over.value = el.scrollWidth > el.clientWidth + 1
  atEnd.value = el.scrollLeft + el.clientWidth >= el.scrollWidth - 2
}
useResizeObserver(wrap, measure)
watch([shown, columns, stacked], () => requestAnimationFrame(measure), { flush: 'post' })
let raf = 0
function onScroll() {
  cancelAnimationFrame(raf)
  raf = requestAnimationFrame(measure)
}
onBeforeUnmount(() => cancelAnimationFrame(raf))
</script>

<template>
  <div ref="root" class="dataset-table">
  <!-- 手機、小表：一列一塊 -->
  <dl v-if="stacked && pairs" class="pairs">
    <div v-for="(r, i) in shown" :key="i" :class="{ long: isLong(cell(columns[1], r[columns[1].j]), cell(columns[0], r[columns[0].j])) }">
      <dt>{{ cell(columns[0], r[columns[0].j]) }}</dt>
      <dd :class="{ num: columns[1].digits }">{{ cell(columns[1], r[columns[1].j]) }}</dd>
    </div>
  </dl>
  <div v-else-if="stacked" class="stacked">
    <section v-for="(r, i) in shown" :key="i" class="blk">
      <h3 class="blk-title">
        <RouterLink v-if="linkKey === columns[0].key && slugOf(r)" :to="`/reports/${slugOf(r)}`">{{ cell(columns[0], r[columns[0].j]) }}</RouterLink>
        <template v-else>{{ cell(columns[0], r[columns[0].j]) }}</template>
      </h3>
      <dl>
        <div v-for="c in columns.slice(1).filter((c) => r[c.j] !== null && r[c.j] !== undefined && r[c.j] !== '')" :key="c.key" :class="{ long: !c.digits && isLong(cell(c, r[c.j]), c.title) }">
          <dt>{{ c.title }}</dt>
          <dd :class="{ num: c.digits }">
            <RouterLink v-if="linkKey === c.key && slugOf(r)" :to="`/reports/${slugOf(r)}`">{{ cell(c, r[c.j]) }}</RouterLink>
            <template v-else>{{ cell(c, r[c.j]) }}</template>
          </dd>
        </div>
      </dl>
    </section>
  </div>
  <div v-else class="scroller">
    <p v-if="over" class="swipe-hint" aria-hidden="true">← 左右滑動看更多 →</p>
    <div class="fade-box" :class="{ fade: over && !atEnd }">
    <div ref="wrap" class="table-wrap pinned" :class="{ lead2 }" @scroll.passive="onScroll">
      <table class="plain">
        <thead>
          <tr>
            <th v-for="(c, k) in columns" :key="c.key" scope="col" :class="{ 'num-r': c.right, long: c.long }" :style="k === 0 || (lead2 && k === 1) ? undefined : { minWidth: thMin(c.title) }" :aria-sort="sortable ? ariaSort(c.j) : undefined">
              <button v-if="sortable" type="button" class="sort" :title="`依${c.title}排序`" @click="toggleSort(c.j)">
                <span>{{ splitTitle(c.title).main }}<span v-if="splitTitle(c.title).unit" class="unit">{{ splitTitle(c.title).unit }}</span></span>
                <svg class="arrow" :class="{ on: sortCol === c.j, desc: sortCol === c.j && sortDir === 'desc' }" viewBox="0 0 8 10" width="8" height="10" aria-hidden="true"><path d="M4 1v8M1 4l3-3 3 3" fill="none" stroke="currentColor" stroke-width="1.4" /></svg>
              </button>
              <template v-else>{{ splitTitle(c.title).main }}<span v-if="splitTitle(c.title).unit" class="unit">{{ splitTitle(c.title).unit }}</span></template>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, i) in shown" :key="i">
            <td v-for="c in columns" :key="c.key" :class="[c.right ? 'num-r' : c.digits ? 'num' : undefined, { long: c.long }]">
              <RouterLink v-if="linkKey === c.key && slugOf(r)" :to="`/reports/${slugOf(r)}`">{{ cell(c, r[c.j]) }}</RouterLink>
              <template v-else>{{ cell(c, r[c.j]) }}</template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    </div>
  </div>
  <nav v-if="paged" class="pager" aria-label="分頁">
    <span class="range">第 <span class="num">{{ num(from) }}–{{ num(to) }}</span> 列，共 <span class="num">{{ num(sorted.length) }}</span> 列</span>
    <span class="ctl">
      <button type="button" class="btn" :disabled="page <= 1" @click="go(page - 1)">上一頁</button>
      <label class="jump">
        <input class="num" type="number" inputmode="numeric" min="1" :max="pages" :value="page" aria-label="頁碼" @change="onPageInput" />
        <span class="num of">/ {{ num(pages) }}</span>
      </label>
      <button type="button" class="btn" :disabled="page >= pages" @click="go(page + 1)">下一頁</button>
    </span>
  </nav>
  <div v-if="collapsed" class="more">
    <button type="button" class="btn" @click="expanded = true">顯示全部 <span class="num">{{ num(sorted.length) }}</span> 列</button>
  </div>
  <div v-else-if="expanded" class="more less">
    <button type="button" class="link-btn" @click="collapse">只顯示前 <span class="num">{{ previewN }}</span> 列</button>
  </div>
  </div>
</template>

<style scoped>
table.plain td { white-space: nowrap; }
/* 長文字欄（說明、意思）可以換行，但不要擠成一條 */
table.plain td.long { white-space: normal; min-width: 12em; max-width: 24em; }
/* 表頭可以換行（長表頭不會把數字欄撐得很寬） */
table.plain th { white-space: normal; min-width: 4.5em; max-width: 9em; vertical-align: bottom; }
table.plain th.long { min-width: 8em; }
.unit { display: inline-block; white-space: nowrap; }
table.plain tbody tr:first-child td { border-top: 0; }
@media (hover: hover) { table.plain tbody tr:hover td { background: var(--c-paper-2); } }

/* 第一欄固定（sticky 的格線要 separate 才會跟著走）；第一欄文字可以換行；至少約 8em（手機 6em），避免長名稱擠成四五行 */
.pinned table.plain { border-collapse: separate; border-spacing: 0; }
.pinned table.plain th:first-child, .pinned table.plain td:first-child {
  position: sticky; left: 0; z-index: 1; background: var(--c-sheet); white-space: normal; min-width: min(8em, 30vw); max-width: 14em;
  border-right: var(--rule-hair) solid var(--c-rule); padding-right: var(--space-sm);
}
.pinned table.plain th:nth-child(2), .pinned table.plain td:nth-child(2) { padding-left: var(--space-sm); }
/* 排名＋名稱一起固定：名稱欄的 left 是量出來的排名欄寬（--lead0，measure()） */
.lead2 table.plain th:first-child, .lead2 table.plain td:first-child { white-space: nowrap; min-width: 0; border-right: 0; padding-right: var(--space-xs); }
.lead2 table.plain th:nth-child(2), .lead2 table.plain td:nth-child(2) {
  position: sticky; left: var(--lead0, 3rem); z-index: 1; background: var(--c-sheet); white-space: normal; min-width: 5em; max-width: 9em;
  padding-left: 0; padding-right: var(--space-sm); border-right: var(--rule-hair) solid var(--c-rule);
}
.lead2 table.plain th:nth-child(3), .lead2 table.plain td:nth-child(3) { padding-left: var(--space-sm); }
@media (hover: hover) {
  .pinned table.plain tbody tr:hover td:first-child, .lead2 table.plain tbody tr:hover td:nth-child(2) { background: var(--c-paper-2); }
}

/* 橫向捲動提示：表上方一行小字＋右緣淡出 */
.fade-box { position: relative; }
.swipe-hint { margin: 0 0 var(--space-2xs); text-align: right; font-size: var(--text-xs); color: var(--c-muted); }
.fade-box::after {
  content: ''; position: absolute; top: 0; right: 0; bottom: 0; width: 28px; pointer-events: none;
  background: linear-gradient(to right, transparent, var(--c-sheet)); opacity: 0; transition: opacity 150ms ease;
}
.fade-box.fade::after { opacity: 1; }

.sort {
  appearance: none; border: 0; background: transparent; padding: 0; margin: 0; cursor: pointer;
  display: inline-flex; align-items: flex-end; gap: 6px; min-height: 28px; text-align: inherit;
  font: inherit; color: inherit;
}
th.num-r .sort { justify-content: flex-end; }
@media (hover: hover) { .sort:hover { color: var(--c-ink); } }
.arrow { flex: none; opacity: 0.35; margin-bottom: 0.3em; }
.arrow.on { opacity: 1; color: var(--c-ink); }
.arrow.desc { transform: rotate(180deg); }
th[aria-sort='ascending'], th[aria-sort='descending'] { color: var(--c-ink); }

/* 手機卡片：每個欄位一行「標籤 … 數值」；長的值放到標籤下一行 */
.stacked .blk { padding: var(--space-sm) 0; border-top: var(--rule-hair) solid var(--c-rule); }
.stacked .blk:first-child { border-top: 0; padding-top: 0; }
.stacked .blk:last-child { padding-bottom: 0; }
.blk-title { font-size: var(--text-base); margin-bottom: var(--space-2xs); }
.stacked dl, .pairs { margin: 0; }
.stacked dl > div, .pairs > div {
  display: flex; align-items: baseline; justify-content: space-between; gap: var(--space-md); min-width: 0; padding: 3px 0;
}
.stacked dt, .pairs dt { color: var(--c-muted); font-size: var(--text-sm); min-width: 0; }
.stacked dd, .pairs dd { margin: 0; font-size: var(--text-sm); color: var(--c-ink-2); text-align: right; white-space: nowrap; flex: none; }
.stacked dl > div.long, .pairs > div.long { display: block; }
.stacked dl > div.long dd, .pairs > div.long dd { white-space: normal; text-align: left; overflow-wrap: anywhere; margin-top: 2px; }
/* 兩欄表：每列一行，列間細線 */
.pairs > div { padding: var(--space-xs) 0; border-top: var(--rule-hair) solid var(--c-rule); }
.pairs > div:first-child { border-top: 0; padding-top: 0; }
.pairs dt { color: var(--c-ink-2); }
.pairs dd { color: var(--c-ink); }

.more { margin-top: var(--space-sm); padding-top: var(--space-sm); border-top: var(--rule-hair) solid var(--c-rule); }
.more .btn { width: 100%; }
.more.less { border-top: 0; padding-top: 0; }
.link-btn {
  appearance: none; border: 0; background: transparent; padding: 0; cursor: pointer; min-height: 36px;
  font-size: var(--text-sm); color: var(--c-muted); text-decoration: underline; text-decoration-color: var(--c-rule-2); text-underline-offset: 0.18em;
}
@media (hover: hover) { .link-btn:hover { color: var(--c-ink); } }
@media (pointer: coarse) { .link-btn { min-height: 44px; } }
.pager {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-xs) var(--space-md);
  margin-top: var(--space-sm); padding-top: var(--space-sm); border-top: var(--rule-hair) solid var(--c-rule);
  font-size: var(--text-sm); color: var(--c-muted);
}
.range { white-space: nowrap; }
.ctl { display: inline-flex; align-items: center; gap: var(--space-xs); }
.jump { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
.jump input {
  appearance: textfield; -moz-appearance: textfield; width: 4.5em; min-height: 36px; padding: 0 var(--space-xs); text-align: right;
  font-size: 1rem; color: var(--c-ink); background: var(--c-sheet);
  border: var(--rule-hair) solid var(--c-muted); border-radius: 0;
}
.jump input::-webkit-outer-spin-button, .jump input::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
.of { font-size: var(--text-sm); }
@media (pointer: coarse) {
  .sort { min-height: 44px; }
  .jump input { min-height: 44px; }
}
@media (max-width: 40rem) {
  .pinned table.plain th:first-child, .pinned table.plain td:first-child { min-width: min(6em, 30vw); max-width: 8.5em; }
  table.plain th, table.plain td { padding-right: var(--space-xs); }
  .lead2 table.plain th:nth-child(2), .lead2 table.plain td:nth-child(2) { max-width: 7.5em; }
  table.plain td.long { min-width: 11em; max-width: 16em; }
  .pager { justify-content: flex-start; }
  .ctl { width: 100%; justify-content: space-between; }
  .ctl .btn { padding: 0 var(--space-sm); }
}
</style>
