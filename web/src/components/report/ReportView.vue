<script setup lang="ts">
// 通用報表：依 charts 陣列渲染（圖或表），一列一張、每張各自一頁（sheet）。
// 順序：總覽表 → 圖 → 每期明細（見 reportData.orderCharts）。每張右上角：說明（?）、下載 CSV、全螢幕。
// 說明：短的在標題下方展開；有看圖規則的開對話框（chartHelp.ts）。
// 段落標題（type 'section'）：整列寬的小標題，沒有資料、沒有按鈕；id 是 sec-1、sec-2…，可以用 #sec-1 連過去。
// 有兩段以上時，最上面列出段落連結。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { isSection, type Dataset, type ReportDetail } from '../../../functions/api/types'
import AppIcon from '../AppIcon.vue'
import ReportChart from './ReportChart.vue'
import DatasetTable from './DatasetTable.vue'
import { chartCaption, downloadCsv, orderCharts } from './reportData'
import { chartHelp, type HelpEntry } from './chartHelp'
import HelpDialog from './HelpDialog.vue'
import { sentences } from './description'

const props = defineProps<{ report: ReportDetail }>()
const full = ref<number | null>(null)
const openNote = ref<number | null>(null)          // 展開短說明的那一張
const dialog = ref<{ entry: HelpEntry; title: string } | null>(null)
function showHelp(i: number, entry: HelpEntry, title: string) {
  if (entry.guide) dialog.value = { entry, title }
  else openNote.value = openNote.value === i ? null : i
}
// 圖下說明：同一句只在這一頁第一次出現時完整顯示，之後換成短句（色帶、縮放）或省略
const SHORT: [RegExp, string][] = [
  [/色帶/, '灰色帶：純隨機的 5%–95% 範圍。'],
  [/滑桿|縮放/, '縮放方式同上。'],
]
function dedupeCaptions(caps: string[]): string[] {
  const seen = new Set<string>()
  return caps.map((cap) => sentences(cap).map((s) => {
    if (!seen.has(s)) { seen.add(s); return s }
    return SHORT.find(([re]) => re.test(s))?.[1] ?? ''
  }).join(''))
}
const items = computed(() => {
  let n = 0
  const list = orderCharts(props.report.charts).map((c) => {
    if (isSection(c)) return { kind: 'section' as const, c, id: `sec-${++n}` }
    const ds = props.report.datasets[c.dataset] as Dataset | undefined
    return { kind: 'data' as const, c, ds, caption: chartCaption(c, ds), help: chartHelp(props.report.slug, props.report.kind, c) }
  })
  const caps = dedupeCaptions(list.map((it) => (it.kind === 'data' ? it.caption : '')))
  list.forEach((it, k) => { if (it.kind === 'data') it.caption = caps[k] })
  return list
})
const sections = computed(() => items.value.flatMap((it) => (it.kind === 'section' ? [{ id: it.id, title: it.c.title }] : [])))

function csv(dataset: string) {
  const ds = props.report.datasets[dataset]
  if (ds) downloadCsv(`${props.report.slug}_${dataset}.csv`, ds)
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') full.value = null
}
watch(full, (v) => {
  document.documentElement.style.overflow = v === null ? '' : 'hidden'
  if (v === null) window.removeEventListener('keydown', onKey)
  else window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  document.documentElement.style.overflow = ''
  window.removeEventListener('keydown', onKey)
})
</script>

<template>
  <div class="report-sheets">
    <nav v-if="sections.length > 1" class="toc" aria-label="本頁段落">
      <span class="toc-label">本頁段落</span>
      <RouterLink v-for="s in sections" :key="s.id" :to="{ hash: `#${s.id}` }" class="toc-link">{{ s.title }}</RouterLink>
    </nav>
    <template v-for="(it, i) in items" :key="i">
    <header v-if="it.kind === 'section'" :id="it.id" class="report-section">
      <h2>{{ it.c.title }}</h2>
    </header>
    <section v-else class="sheet item" :class="{ fs: full === i, table: it.c.type === 'table' }">
      <header class="sheet-head">
        <div class="actions">
          <button
            v-if="it.help" class="icon-btn help" type="button"
            :title="it.help.guide ? '怎麼看這張圖' : '這張圖在看什麼'" :aria-label="`說明：${it.c.title}`"
            :aria-expanded="it.help.guide ? undefined : openNote === i" :aria-haspopup="it.help.guide ? 'dialog' : undefined"
            :aria-controls="it.help.guide ? undefined : `help-${i}`"
            @click="showHelp(i, it.help, it.c.title)"
          ><AppIcon name="help" /></button>
          <button v-if="it.ds" class="btn csv" type="button" title="下載這張圖／表的資料（CSV）" aria-label="下載 CSV" @click="csv(it.c.dataset)">
            <AppIcon name="download" /><span class="csv-label">CSV</span>
          </button>
          <button class="icon-btn" type="button" :title="full === i ? '離開全螢幕（Esc）' : '全螢幕'" :aria-label="full === i ? '離開全螢幕' : '全螢幕'" @click="full = full === i ? null : i">
            <AppIcon :name="full === i ? 'collapse' : 'expand'" />
          </button>
        </div>
        <h2>{{ it.c.title }}</h2>
      </header>
      <p v-if="it.help && !it.help.guide && openNote === i" :id="`help-${i}`" class="note">{{ it.help.short }}</p>
      <p v-if="!it.ds" class="missing" role="alert">找不到資料表 <span class="num">{{ it.c.dataset }}</span></p>
      <DatasetTable v-else-if="it.c.type === 'table'" :dataset="it.ds" :page-size="full === i ? 50 : 20" :preview="full === i ? 0 : 10" stack />
      <ReportChart v-else :chart="it.c" :dataset="it.ds" />
      <p v-if="it.caption" class="sheet-foot">{{ it.caption }}</p>
    </section>
    </template>
    <HelpDialog :entry="dialog?.entry ?? null" :title="dialog?.title ?? ''" @close="dialog = null" />
  </div>
</template>

<style scoped>
.note { margin: 0 0 var(--space-sm); padding: var(--space-xs) var(--space-sm); background: var(--c-paper-2); border-left: var(--rule-bar) solid var(--c-accent); color: var(--c-ink-2); font-size: var(--text-sm); max-width: 70ch; }
.help { color: var(--c-ink-2); }
.report-sheets { display: flex; flex-direction: column; gap: var(--space-xl); min-width: 0; }
.item { --chart-h: 440px; }
.sheet-head { align-items: center; flex-wrap: nowrap; }
.sheet-head h2 { flex: 1; }
/* 按鈕在 DOM 裡排在標題前面（手機要靠 float 讓標題繞過去），桌面用 order 放回右邊 */
.actions { display: flex; align-items: center; gap: var(--space-2xs); flex: none; order: 1; }
.csv { min-height: 32px; padding: 0 var(--space-sm); border-color: var(--c-rule-2); }
.missing { color: var(--c-bad); }

/* 段落標題：放在紙上（不是 sheet），字比圖表標題大一級，底下一條 2px 墨線；和上一段之間多留一點空 */
.report-section { margin-top: var(--space-lg); padding-bottom: var(--space-xs); border-bottom: var(--rule-bar) solid var(--c-ink); scroll-margin-top: var(--space-3xl); }
.report-section:first-child, .toc + .report-section { margin-top: 0; }
.report-section h2 { font-size: var(--text-xl); }
.toc { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-xs); font-size: var(--text-sm); }
.toc-label { color: var(--c-muted); margin-right: var(--space-2xs); }
/* 和 /reports 的主題 chips 同一種樣子 */
.toc-link {
  display: inline-flex; align-items: center; min-height: 34px; padding: 0 var(--space-sm); white-space: nowrap;
  font: 500 var(--text-sm)/1 var(--font-display); color: var(--c-ink-2); text-decoration: none;
  border: var(--rule-hair) solid var(--c-rule); border-radius: var(--radius-control);
}
@media (hover: hover) { .toc-link:hover { color: var(--c-ink); border-color: var(--c-rule-2); } }

/* 全螢幕：蓋住整個視窗（iPhone 不支援原生 Fullscreen API，所以用 fixed） */
.item.fs { position: fixed; inset: 0; z-index: 1000; overflow: auto; --chart-h: calc(100dvh - 150px); padding-bottom: calc(var(--space-lg) + env(safe-area-inset-bottom)); }

@media (max-width: 60rem) { .item { --chart-h: 380px; } }
@media (max-width: 40rem) {
  .report-sheets { gap: var(--space-lg); }
  .report-section { margin-top: var(--space-sm); }
  .report-section h2 { font-size: var(--text-lg); }
  .item { --chart-h: 290px; }
  .item.fs { --chart-h: calc(100dvh - 170px); }
  /* 手機：短說明、圖下說明至少 16px、行距寬一點 */
  .note { font-size: var(--text-base); line-height: 1.7; }
  .item .sheet-foot { font-size: var(--text-base); line-height: 1.7; }
  /* 段落連結：一行、可在列內橫向滑動（不會讓整頁橫向捲動） */
  .toc { flex-wrap: nowrap; overflow-x: auto; margin-inline: calc(-1 * var(--gutter)); padding: 0 var(--gutter) 2px; scrollbar-width: none; }
  .toc::-webkit-scrollbar { display: none; }
  .toc-label, .toc-link { flex: none; }
  /* 圖表標題：按鈕浮在右上，標題第二行起可以用滿整個寬度；CSV 只留圖示 */
  .sheet-head { display: flow-root; }
  .sheet-head h2 { text-wrap: pretty; }
  .sheet-head .actions { float: right; margin: -10px -8px -14px var(--space-xs); gap: 0; }
  .csv { position: relative; padding: 0; width: 40px; border-color: transparent; }
  .csv-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
}
@media (pointer: coarse) { .csv, .toc-link { min-height: 44px; } }
@media (pointer: coarse) and (max-width: 40rem) { .csv { width: 44px; } }
</style>
