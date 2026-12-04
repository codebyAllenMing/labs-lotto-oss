<script setup lang="ts">
// 單份報表：麵包屑（報表 › 彩種 › 這份）、頁首（ReportIntro：標題、說明、免責聲明；右側一張小定義表：彩種、類型、截至期別、發布時間、參數），
// 內容交給 ReportView；最後是同彩種的上一份／下一份。
// 「報表」那一格：上一頁就是清單 → 瀏覽器上一頁（篩選、捲動位置都留著）；否則開最後一次看過的清單網址。
// 上一份／下一份用 replace，所以從清單點進來、連看幾份之後，按「報表」或瀏覽器上一頁都還是回到原本的清單。
// 舊網址：slug 含截至期別，每期自動重做後舊版會從 D1 移除。找不到時從 /api/reports 找同一系列（策略＋彩種＋參數後綴）
// 最新的一份，用 replace 換過去並在頁首註明「已換成最新一期的版本」；找不到同系列就顯示找不到頁面（NotFoundPage）。
// 公開 API 不給站主專用的資料表（下一期輸出），privateCount > 0 時在頁首下方註明一行；完整版在 /me/reports/:slug（MeReportPage）。
import { computed, watchEffect } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { api } from '../api'
import { useAsync } from '../composables/useAsync'
import { gameName } from '../format'
import { goBackToReports, lastReportsPath } from '../navigation'
import StateView from '../components/StateView.vue'
import AppIcon from '../components/AppIcon.vue'
import ReportView from '../components/report/ReportView.vue'
import ReportIntro from '../components/report/ReportIntro.vue'
import { orderedSeries, parseSlug } from '../components/report/reportCatalog'
import type { ReportMeta } from '../api'
import NotFoundPage from './NotFoundPage.vue'

const props = defineProps<{ slug: string }>()
const router = useRouter()

/** API 回 404（或 slug 格式不符）時 unwrap 丟出的訊息。 */
const isNotFound = (msg: string) => /找不到這份報表|slug 格式不正確|HTTP 40[04]/.test(msg)

/** 長 slug 會截斷加 6 碼雜湊（store.py make_slug）：比對參數後綴時去掉雜湊。 */
function suffixKey(slug: string, suffix: string) {
  return slug.length === 44 && /_[0-9a-f]{6}$/.test(slug) ? suffix.slice(0, -7) : suffix
}

/** 同一系列（策略＋彩種＋參數後綴）最新的一份；參數後綴對不上時，若該策略在這個彩種只有一個系列就用它。 */
function newestOfSeries(old: string, list: ReportMeta[]): ReportMeta | null {
  const p = parseSlug(old)
  if (!p.gameCode) return null
  const same = list.filter((r) => {
    const q = parseSlug(r.slug)
    return q.strategy === p.strategy && q.gameCode === p.gameCode && r.slug !== old
  })
  const key = suffixKey(old, p.suffix)
  const exact = same.filter((r) => suffixKey(r.slug, parseSlug(r.slug).suffix) === key)
  const pool = exact.length ? exact : new Set(same.map((r) => parseSlug(r.slug).suffix)).size === 1 ? same : []
  return pool.reduce<ReportMeta | null>((best, r) => (!best || (r.as_of_period ?? 0) > (best.as_of_period ?? 0) ? r : best), null)
}

// 載入：找到 → 報表；404 → 找同系列最新版換過去（回 null，頁面在換頁前不顯示錯誤）；都沒有 → 丟出 NOT_FOUND
const NOT_FOUND = '__not_found__'
const report = useAsync(async () => {
  try {
    return await api.report(props.slug)
  } catch (e) {
    const msg = e instanceof Error ? e.message : String(e)
    if (!isNotFound(msg)) throw e
    // 清單有 60 秒瀏覽器快取，可能還沒有新版：這裡繞過快取重抓
    const res = await fetch('/api/reports', { cache: 'no-cache' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const hit = newestOfSeries(props.slug, (await res.json()) as ReportMeta[])
    if (!hit) throw new Error(NOT_FOUND)
    await router.replace({ path: `/reports/${hit.slug}`, query: router.currentRoute.value.query, hash: router.currentRoute.value.hash, state: { replacedFrom: props.slug } })
    return null
  }
}, [() => props.slug])
const notFound = computed(() => report.error.value === NOT_FOUND)
// 從舊網址換過來的（history.state 帶 replacedFrom）：頁首註明
const replacedFrom = typeof window !== 'undefined' ? ((window.history.state as { replacedFrom?: string } | null)?.replacedFrom ?? null) : null

// 分頁標題：報表名稱（router.afterEach 先設成「報表」，載完再換）
watchEffect(() => {
  const t = report.data.value?.title
  if (t) document.title = `${t.split('｜')[0].trim()}｜${gameName(report.data.value?.game)}｜Labs-Lotto`
  else if (notFound.value) document.title = '找不到報表｜Labs-Lotto'
})
// 同彩種的報表，順序和報表清單一樣（reportCatalog 的 orderedSeries），找出上一份／下一份。
// 同一策略有多組參數（例如熱號近 10／20／30／100 期）時，標題後面加參數說明才分得出來。
const all = useAsync(() => api.reports())
const siblings = computed(() => {
  const game = report.data.value?.game ?? null
  const key = game ?? '_'
  return orderedSeries((all.data.value ?? []).filter((r) => (r.game ?? null) === game))
    .map((s) => ({ slug: s.byGame[key]?.slug, title: s.label ? `${s.title}（${s.label}）` : s.title }))
    .filter((r): r is { slug: string; title: string } => !!r.slug)
})
const pos = computed(() => siblings.value.findIndex((r) => r.slug === props.slug))
const prev = computed(() => (pos.value > 0 ? siblings.value[pos.value - 1] : null))
const next = computed(() => (pos.value >= 0 && pos.value < siblings.value.length - 1 ? siblings.value[pos.value + 1] : null))
const gameListPath = computed(() => {
  const g = report.data.value?.game
  return g ? { path: '/reports', query: { game: g } } : '/reports'
})
function back(e: MouseEvent) {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return // 讓瀏覽器開新分頁
  e.preventDefault()
  goBackToReports(router)
}
// 麵包屑最後一格：標題慣例是「策略｜彩種｜截至期別」，取第一段（頁首、說明、定義表在 ReportIntro）
const heading = computed(() => ({ main: (report.data.value?.title ?? '').split('｜')[0].trim() }))
</script>

<template>
  <!-- 外層固定一個 div：換頁轉場（App.vue）掛在頁面的根元素上，根元素若是 StateView 的 v-if 分支，資料載完換分支時會再淡入一次 -->
  <NotFoundPage v-if="notFound" heading="找不到這份報表" lead="這份報表可能已經下架，也找不到同一系列較新的版本。可以回報表清單找找看。" />
  <div v-else class="report-page">
  <StateView :loading="report.loading.value || (!report.data.value && !report.error.value)" :error="report.error.value" :empty="!report.data.value">
    <article v-if="report.data.value" class="report">
      <nav class="crumbs" aria-label="目前位置">
        <ol>
          <li><a :href="router.resolve(lastReportsPath).href" class="crumb-back" @click="back"><AppIcon name="chevron" class="chev" />報表</a></li>
          <li><RouterLink :to="gameListPath">{{ gameName(report.data.value.game) }}</RouterLink></li>
          <li aria-current="page"><span>{{ heading.main }}</span></li>
        </ol>
      </nav>
      <p v-if="replacedFrom" class="replaced small" role="status">已換成最新一期的版本<template v-if="parseSlug(replacedFrom).period">（原網址是截至 <span class="num">{{ parseSlug(replacedFrom).period }}</span> 期的舊版，已下架）</template></p>
      <ReportIntro :report="report.data.value" />
      <!-- 公開 API 拿掉了站主專用的資料表（下一期輸出）：只說有，不說內容 -->
      <p v-if="report.data.value.privateCount > 0" class="private-note small muted">這份報表另有下一期輸出，只在站主專區顯示。</p>
      <ReportView :report="report.data.value" />
      <nav v-if="prev || next" class="pager" :aria-label="`${gameName(report.data.value.game)}的其他報表`">
        <RouterLink v-if="prev" :to="`/reports/${prev.slug}`" replace class="pg prev">
          <span class="pg-label"><AppIcon name="chevron" class="chev" />上一份</span>
          <span class="pg-title">{{ prev.title }}</span>
        </RouterLink>
        <span v-else class="pg prev empty" aria-hidden="true" />
        <RouterLink v-if="next" :to="`/reports/${next.slug}`" replace class="pg next">
          <span class="pg-label">下一份<AppIcon name="chevron" class="chev" /></span>
          <span class="pg-title">{{ next.title }}</span>
        </RouterLink>
        <span v-else class="pg next empty" aria-hidden="true" />
        <p class="pg-count small muted">
          {{ gameName(report.data.value.game) }}第 <span class="num">{{ pos + 1 }}</span>／<span class="num">{{ siblings.length }}</span> 份 ·
          <RouterLink :to="gameListPath">全部{{ gameName(report.data.value.game) }}報表</RouterLink>
        </p>
      </nav>
    </article>
  </StateView>
  </div>
</template>

<style scoped>
.crumbs { font: 500 var(--text-sm)/1.2 var(--font-display); margin-bottom: var(--space-xs); }
.crumbs ol { display: flex; align-items: center; min-width: 0; margin: 0; padding: 0; list-style: none; }
.crumbs li { display: flex; align-items: center; min-width: 0; white-space: nowrap; color: var(--c-muted); }
.crumbs li + li::before { content: '›'; padding: 0 var(--space-xs); color: var(--c-muted); }
.crumbs a { display: inline-flex; align-items: center; min-height: 32px; color: var(--c-ink); text-decoration: none; box-shadow: inset 0 -1px 0 transparent; }
@media (hover: hover) { .crumbs a:hover { box-shadow: inset 0 -1px 0 var(--c-accent); } }
.crumbs li[aria-current] { flex: 1; }
.crumbs li[aria-current] span { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.crumb-back .chev { width: 1em; height: 1em; margin: 0 2px 0 -3px; transform: rotate(90deg); }
.pager { display: grid; grid-template-columns: 1fr 1fr; margin-top: var(--space-2xl); border-top: var(--rule-bar) solid var(--c-rule-2); }
.pg { display: flex; flex-direction: column; gap: var(--space-2xs); min-width: 0; padding: var(--space-sm) 0; text-decoration: none; color: var(--c-ink); border-bottom: var(--rule-hair) solid var(--c-rule); }
.pg.next { text-align: right; align-items: flex-end; padding-left: var(--space-md); border-left: var(--rule-hair) solid var(--c-rule); }
.pg.prev { padding-right: var(--space-md); }
.pg-label { display: inline-flex; align-items: center; gap: 2px; font: 500 var(--text-xs)/1.2 var(--font-display); color: var(--c-muted); }
.pg-title { font: 600 var(--text-base)/1.3 var(--font-display); letter-spacing: var(--tracking-display); max-width: 100%; overflow-wrap: anywhere; text-wrap: balance; }
.pg .chev { width: 1em; height: 1em; }
.pg.prev .chev { transform: rotate(90deg); }
.pg.next .chev { transform: rotate(-90deg); }
@media (hover: hover) { a.pg:hover .pg-title { text-decoration: underline; text-decoration-color: var(--c-accent); text-underline-offset: 0.18em; } }
.pg-count { grid-column: 1 / -1; padding-top: var(--space-xs); }
.pg-count a { display: inline-flex; align-items: center; min-height: 44px; }
.private-note { margin: 0 0 var(--space-md); padding-left: var(--space-sm); border-left: var(--rule-hair) solid var(--c-rule-2); }
.replaced { margin: 0 0 var(--space-sm); padding: var(--space-xs) var(--space-sm); border-left: var(--rule-bar) solid var(--c-accent); color: var(--c-ink-2); overflow-wrap: anywhere; }

@media (pointer: coarse) { .crumbs a { min-height: 44px; } .pg { min-height: 64px; } }
</style>
