<script setup lang="ts">
// 報表列表：依主題分組（分類寫在 components/report/reportCatalog.ts）。一次只看一個彩種（不做「全部」），
// 這個彩種沒有的報表就不列，整組都沒有就整組不顯示。
// 篩選狀態（彩種、搜尋字、主題）都放在 URL query：?game=super638&q=熱號&group=backtest，
// 從報表頁按上一頁回來會還原。改篩選一律用 router.replace，不會塞滿瀏覽紀錄。
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter, type LocationQuery } from 'vue-router'
import { useAsync } from '../composables/useAsync'
import { useGame } from '../composables/useGame'
import { api, GAMES, type GameCode, type ReportMeta } from '../api'
import { GAME_NAMES, gameName, pct, ratio } from '../format'
import StateView from '../components/StateView.vue'
import AppIcon from '../components/AppIcon.vue'
import {
  BACKTEST_FAMILIES, GROUP_IDS, REPORT_GROUPS, buildSeries, norm,
  type GroupId, type SeriesRow,
} from '../components/report/reportCatalog'

const route = useRoute()
const router = useRouter()
const { game: siteGame } = useGame()

// ---------- 篩選狀態 ⇄ URL query ----------
const one = (v: LocationQuery[string]) => (Array.isArray(v) ? v[0] : v) ?? ''
// 網址沒指定彩種 → 用全站目前的彩種（首頁／歷史頁最後選的；第一次是威力彩）
const readGame = (q: LocationQuery): GameCode => {
  const v = one(q.game)
  return (GAMES as readonly string[]).includes(v) ? (v as GameCode) : siteGame.value
}
const readGroup = (q: LocationQuery): 'all' | GroupId => {
  const v = one(q.group)
  return (GROUP_IDS as string[]).includes(v) ? (v as GroupId) : 'all'
}
const scope = ref(readGame(route.query))
const group = ref(readGroup(route.query))
const qInput = ref(one(route.query.q))
const q = computed(() => qInput.value.trim())

// 上一頁／前一頁改了 URL → 同步回畫面（只在本頁時；離開動畫期間 route 已經是別頁，不理它）
watch(
  () => route.query,
  (query) => {
    if (route.name !== 'reports') return
    scope.value = readGame(query)
    group.value = readGroup(query)
    if (one(query.q) !== q.value) qInput.value = one(query.q)
  },
)
// 畫面改了 → 寫回 URL（保留其他 query key）
watch([scope, group, q], () => {
  if (route.name !== 'reports') return
  const next: Record<string, string | string[] | null> = {}
  for (const [k, v] of Object.entries(route.query)) if (k !== 'game' && k !== 'group' && k !== 'q') next[k] = v as string
  next.game = scope.value
  if (q.value) next.q = q.value
  if (group.value !== 'all') next.group = group.value
  const same = one(route.query.game) === (next.game ?? '') && one(route.query.q) === (next.q ?? '') && one(route.query.group) === (next.group ?? '')
  if (!same) router.replace({ query: next })
})
function clearSearch() {
  qInput.value = ''
}
// 清除篩選：只清搜尋字和主題，彩種不動（一定是兩個之一）
function resetAll() {
  qInput.value = ''
  group.value = 'all'
}
// 這裡切彩種也同步全站彩種，首頁／歷史頁會跟著
watch(scope, (g) => { siteGame.value = g })

// ---------- 資料 ----------
const list = useAsync(() => api.reports())

// 回測的關鍵數字：從同一期的「選號策略排行榜」一次拿到 17 份回測的成績（每彩種只抓 1 份，不逐份抓）
// 新版排行榜（by_fixed）：主要指標是「固定獎回收率」，結論也跟著它；含大獎報酬率只是附帶顯示。
// 舊版排行榜（2026-11-30 以前發布，只有 by_roi）：照舊顯示報酬率、去掉最大一筆和結論。
type Roi =
  | { kind: 'fixed'; fixed: number | null; roiAll: number | null; topTier: string; verdict: string }
  | { kind: 'roi'; roi: number | null; roiEx: number | null; verdict: string }
type RandomMid = { kind: 'fixed' | 'roi'; median: number }
const rankingSlugs = computed(() =>
  (list.data.value ?? []).filter((r) => r.slug.startsWith('strategy_ranking_')).map((r) => r.slug),
)
const ranking = useAsync(async () => {
  const out = { bySlug: {} as Record<string, Roi>, random: {} as Record<string, RandomMid> }
  const details = await Promise.allSettled(rankingSlugs.value.map((s) => api.report(s)))
  for (const d of details) {
    if (d.status !== 'fulfilled') continue
    const fixedDs = d.value.datasets.by_fixed
    const ds = fixedDs ?? d.value.datasets.by_roi
    if (ds) {
      const ci = (name: string) => ds.columns.findIndex((c) => c.startsWith(name))
      const iSlug = ds.columns.indexOf('slug'), iV = ci('結論')
      const iFixed = ci('固定獎回收率'), iAll = ci('含大獎報酬率'), iTier = ci('最大一筆獎項')
      const iRoi = ci('報酬率'), iEx = ci('去掉最大一筆')
      for (const row of ds.rows) {
        const slug = row[iSlug]
        if (typeof slug !== 'string') continue
        const n = (i: number) => (i >= 0 && typeof row[i] === 'number' ? (row[i] as number) : null)
        const verdict = iV >= 0 ? String(row[iV] ?? '') : ''
        out.bySlug[slug] = fixedDs
          ? { kind: 'fixed', fixed: n(iFixed), roiAll: n(iAll), topTier: iTier >= 0 ? String(row[iTier] ?? '') : '', verdict }
          : { kind: 'roi', roi: n(iRoi), roiEx: n(iEx), verdict }
      }
    }
    // 中位數（隨機 50%）代表一般情況；平均會被一兩組中頭獎的隨機結果拉高
    const rnd = d.value.datasets.random
    const kind = fixedDs ? 'fixed' : 'roi'
    const r = rnd?.rows.find((x) => typeof x[0] === 'string' && x[0].startsWith(kind === 'fixed' ? '固定獎回收率' : '報酬率'))
    const iMid = rnd?.columns.indexOf('隨機 50%') ?? -1
    if (r && iMid >= 0 && typeof r[iMid] === 'number' && d.value.game) out.random[d.value.game] = { kind, median: r[iMid] as number }
  }
  return out
}, [rankingSlugs])
const roiOf = (slug: string) => ranking.data.value?.bySlug[slug] ?? null
/** 一次大獎會讓報酬率暴增；差很多時一併顯示（舊版：「去掉最大一筆」；新版：含大獎報酬率和那一筆的獎項）。 */
const showEx = (x: Roi) =>
  x.kind === 'fixed'
    ? x.fixed !== null && x.roiAll !== null && Math.abs(x.roiAll - (x.fixed - 100)) >= 5
    : x.roi !== null && x.roiEx !== null && Math.abs(x.roi - x.roiEx) >= 5

// ---------- 篩選與分組 ----------
const games = computed<string[]>(() => [scope.value])
// 只拿這個彩種的報表：另一個彩種才有的系列（例如看路只有威力彩）不會出現
const byGame = computed(() => (list.data.value ?? []).filter((r) => r.game === scope.value))
const terms = computed(() => q.value.split(/[\s　]+/).map(norm).filter(Boolean))
const matched = computed<SeriesRow[]>(() =>
  buildSeries(byGame.value).filter((s) => {
    if (!terms.value.length) return true
    const hay = norm(`${s.title} ${s.label} ${s.desc}`)
    return terms.value.every((t) => hay.includes(t))
  }),
)
const reportCount = (rows: SeriesRow[]) => rows.reduce((n, s) => n + Object.keys(s.byGame).length, 0)
const groupCounts = computed(() => {
  const m: Record<string, number> = {}
  for (const s of matched.value) m[s.group] = (m[s.group] ?? 0) + Object.keys(s.byGame).length
  return m
})
const chips = computed(() => REPORT_GROUPS.filter((g) => groupCounts.value[g.id] || group.value === g.id))
const sections = computed(() =>
  REPORT_GROUPS.filter((g) => group.value === 'all' || group.value === g.id)
    .map((g) => {
      const rows = matched.value.filter((s) => s.group === g.id)
      const parts =
        g.id === 'backtest'
          ? BACKTEST_FAMILIES.map((f) => ({ id: f.id, title: f.title, rows: rows.filter((s) => s.family === f.id) })).filter((p) => p.rows.length)
          : [{ id: 'all', title: '', rows }]
      return { ...g, rows, parts, count: reportCount(rows) }
    })
    .filter((g) => g.rows.length),
)
const shownCount = computed(() => sections.value.reduce((n, g) => n + g.count, 0))

const primary = (s: SeriesRow): ReportMeta | undefined => s.byGame[scope.value]
// 隨機中位數那一行：彩種只會有一個（games = [scope]），新舊版排行榜的指標不同，說明跟著換
const randomNote = computed(() => {
  const r = ranking.data.value?.random ?? {}
  const shown = games.value.filter((g) => r[g] !== undefined)
  if (!shown.length) return null
  const kind = shown.every((g) => r[g].kind === 'fixed') ? 'fixed' : 'roi'
  const line = shown.map((g) => `${gameName(g)} ${r[g].kind === 'fixed' ? ratio(r[g].median) : pct(r[g].median)}`).join('，')
  return { kind, line }
})
</script>

<template>
  <div class="reports">
    <header class="page-head">
      <h1>報表</h1>
      <p v-if="list.data.value">
        顯示 <span class="num">{{ shownCount }}</span> 份，{{ gameName(scope) }}共 <span class="num">{{ byGame.length }}</span> 份
      </p>
    </header>

    <div class="toolbar">
      <div class="search">
        <AppIcon name="search" class="search-icon" />
        <label for="report-search" class="visually-hidden">搜尋報表名稱</label>
        <input
          id="report-search"
          v-model="qInput"
          type="search"
          enterkeyhint="search"
          autocomplete="off"
          placeholder="搜尋報表，例如：熱號、配對、銷售"
          @keydown.esc="clearSearch"
        />
        <button v-if="qInput" type="button" class="icon-btn clear" aria-label="清除搜尋" @click="clearSearch">
          <AppIcon name="close" />
        </button>
      </div>
      <div class="seg game-seg" role="radiogroup" aria-label="彩種篩選">
        <button v-for="g in GAMES" :key="g" type="button" role="radio" :aria-checked="scope === g" @click="scope = g">{{ GAME_NAMES[g] }}</button>
      </div>
    </div>
    <div v-if="list.data.value" class="chips" role="group" aria-label="報表主題">
      <button type="button" class="chip" :aria-pressed="group === 'all'" @click="group = 'all'">
        全部主題 <span class="num">{{ reportCount(matched) }}</span>
      </button>
      <button v-for="g in chips" :key="g.id" type="button" class="chip" :aria-pressed="group === g.id" @click="group = group === g.id ? 'all' : g.id">
        {{ g.title }} <span class="num">{{ groupCounts[g.id] ?? 0 }}</span>
      </button>
    </div>

    <StateView
      :loading="list.loading.value"
      :error="list.error.value"
      :empty="!!list.data.value && !list.data.value.length"
      empty-text="還沒有發布的報表"
    >
      <div v-if="!sections.length" class="none">
        <p>沒有符合<template v-if="q">「{{ q }}」</template>的報表。</p>
        <button type="button" class="btn" @click="resetAll">清除所有篩選</button>
      </div>

      <!-- 回測成績（排行榜）載完之前 aria-busy：手機上載完後每列會變高，上一頁的捲動還原要等它（navigation.ts 的 mainBusy） -->
      <div class="groups" :aria-busy="ranking.loading.value">
        <section v-for="g in sections" :key="g.id" class="sheet group" :aria-labelledby="`grp-${g.id}`">
          <div class="sheet-head">
            <h2 :id="`grp-${g.id}`">{{ g.title }}</h2>
            <span class="muted small"><span class="num">{{ g.count }}</span> 份</span>
          </div>
          <p class="group-desc">{{ g.desc }}</p>
          <p v-if="g.id === 'backtest' && randomNote?.kind === 'fixed'" class="group-note">
            數字取自同一期的選號策略排行榜。固定獎回收率＝固定獎項拿回的獎金 ÷ 花費（100% 是打平），不算頭獎這類很少開出的大獎（一筆就能把排名翻過來），結論也依它判斷；
            含大獎報酬率是淨值＝（拿回 − 花費）÷ 花費，0% 是打平、−50% 等於回收一半。
            電腦隨機選號 1,000 組的中位數：<span class="num">{{ randomNote.line }}</span>。
          </p>
          <p v-else-if="g.id === 'backtest' && randomNote" class="group-note">
            報酬率（淨值＝（拿回 − 花費）÷ 花費，0% 是打平）取自同一期的選號策略排行榜；電腦隨機選號 1,000 組的報酬率中位數：<span class="num">{{ randomNote.line }}</span>。
          </p>

          <div v-for="part in g.parts" :key="part.id" class="part">
            <h3 v-if="part.title" class="part-head">{{ part.title }}</h3>
            <ul class="rows" :style="{ '--cols': games.length }">
              <li v-for="s in part.rows" :key="s.key" class="row">
                <div class="what">
                  <RouterLink v-if="primary(s)" :to="`/reports/${primary(s)!.slug}`" class="title">{{ s.title }}</RouterLink>
                  <span v-if="s.label" class="label-tag">{{ s.label }}</span>
                  <p v-if="s.desc" class="desc">{{ s.desc }}</p>
                </div>
                <template v-for="gc in games" :key="gc">
                  <RouterLink v-if="s.byGame[gc]" :to="`/reports/${s.byGame[gc].slug}`" class="game">
                    <span class="g-head">
                      <span class="g-asof">截至 <span class="num">{{ s.byGame[gc].as_of_period ?? '—' }}</span></span>
                    </span>
                    <span v-if="s.kind === 'backtest'" class="g-roi">
                      <template v-if="roiOf(s.byGame[gc].slug)"><template v-for="x in [roiOf(s.byGame[gc].slug)!]" :key="x.kind">
                        <template v-if="x.kind === 'fixed'">
                          <span>固定獎回收率 <span class="num">{{ ratio(x.fixed) }}</span></span>
                          <span v-if="showEx(x)" class="g-ex">含大獎報酬率 <span class="num">{{ pct(x.roiAll) }}</span><template v-if="x.topTier">（最大一筆：{{ x.topTier }}）</template></span>
                        </template>
                        <template v-else>
                          <span>報酬率 <span class="num">{{ pct(x.roi) }}</span></span>
                          <span v-if="showEx(x)" class="g-ex">去掉最大一筆 <span class="num">{{ pct(x.roiEx) }}</span></span>
                        </template>
                        <span v-if="x.verdict" class="g-verdict">{{ x.verdict }}</span>
                      </template></template>
                      <span v-else-if="ranking.loading.value" class="g-verdict">成績載入中…</span>
                      <span v-else class="g-verdict">成績見報表</span>
                    </span>
                  </RouterLink>
                </template>
              </li>
            </ul>
          </div>
        </section>
      </div>

      <p class="foot">開獎為隨機，統計不能預測中獎；回測成績是歷史結果，不代表之後會一樣。報表每期開獎後自動用最新一期重做，發布後就凍結，數字不會再重算。</p>
    </StateView>
  </div>
</template>

<style scoped>
.visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

/* ---------- 搜尋＋彩種 ---------- */
.toolbar { display: flex; flex-wrap: wrap; align-items: stretch; gap: var(--space-sm); margin: var(--space-md) 0 var(--space-sm); }
.search { position: relative; flex: 1 1 22rem; max-width: 36rem; min-width: 0; display: flex; align-items: center; }
.search-icon { position: absolute; left: var(--space-sm); color: var(--c-muted); pointer-events: none; }
.search input {
  width: 100%; min-height: 40px; padding: 0 44px 0 calc(var(--space-sm) + 24px);
  background: var(--c-sheet); color: var(--c-ink); border: var(--rule-hair) solid var(--c-rule-2); border-radius: var(--radius-control);
  font-size: var(--text-base);
}
.search input::placeholder { color: var(--c-muted); }
.search input::-webkit-search-cancel-button { display: none; }
.search input:focus-visible { outline-offset: 0; }
.clear { position: absolute; right: 2px; }
.game-seg button { min-height: 40px; }

/* ---------- 主題 chips ---------- */
.chips { display: flex; flex-wrap: wrap; gap: var(--space-xs); margin-bottom: var(--space-lg); }
.chip {
  appearance: none; cursor: pointer; white-space: nowrap; display: inline-flex; align-items: center; gap: var(--space-xs);
  min-height: 34px; padding: 0 var(--space-sm);
  font: 500 var(--text-sm)/1 var(--font-display); color: var(--c-muted);
  background: transparent; border: var(--rule-hair) solid var(--c-rule); border-radius: var(--radius-control);
  box-shadow: inset 0 -2px 0 transparent;
}
.chip .num { font-size: var(--text-xs); }
@media (hover: hover) { .chip:hover { color: var(--c-ink); border-color: var(--c-rule-2); } }
.chip[aria-pressed="true"] { color: var(--c-ink); border-color: var(--c-rule-2); background: var(--c-sheet); box-shadow: inset 0 -2px 0 var(--c-accent); }

/* ---------- 分組 ---------- */
.groups > * + * { margin-top: var(--space-xl); }
.group-desc { color: var(--c-ink-2); font-size: var(--text-sm); max-width: 70ch; }
.group-note { margin-top: var(--space-2xs); color: var(--c-muted); font-size: var(--text-xs); max-width: 80ch; }
.part + .part { margin-top: var(--space-md); }
.part-head {
  margin-top: var(--space-md); padding-bottom: var(--space-2xs); border-bottom: var(--rule-bar) solid var(--c-rule-2);
  font: 500 var(--text-sm)/1.3 var(--font-body); color: var(--c-muted);
}
.part:first-of-type .part-head, .group-desc + .part .rows, .group-note + .part .rows { margin-top: var(--space-sm); }

.rows { list-style: none; margin: 0; padding: 0; }
.row {
  display: grid; grid-template-columns: minmax(0, 1fr) repeat(var(--cols), minmax(10.5rem, 14rem));
  gap: 0 var(--space-md); align-items: stretch;
  padding: var(--space-xs) 0; border-top: var(--rule-hair) solid var(--c-rule);
}
.part-head + .rows .row:first-child { border-top: 0; }
.what { min-width: 0; padding: var(--space-2xs) 0; }
.title { font: 600 var(--text-base)/1.35 var(--font-display); letter-spacing: var(--tracking-display); }
.label-tag { margin-left: var(--space-xs); font-size: var(--text-sm); color: var(--c-ink-2); white-space: nowrap; }
.desc { margin-top: 2px; font-size: var(--text-sm); line-height: 1.45; color: var(--c-muted); max-width: 62ch; }

.game {
  display: flex; flex-direction: column; justify-content: flex-start; gap: 2px; min-width: 0; min-height: 44px;
  padding: var(--space-2xs) var(--space-sm); border-left: var(--rule-hair) solid var(--c-rule);
  color: var(--c-ink-2); text-decoration: none; font-size: var(--text-sm); line-height: 1.35;
}
@media (hover: hover) { a.game:hover { background: var(--c-paper-2); color: var(--c-ink); } }
.g-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 0 var(--space-xs); }
.g-asof { color: var(--c-muted); font-size: var(--text-xs); white-space: nowrap; }
.g-roi { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 var(--space-xs); }
.g-roi .num { color: var(--c-ink); }
.g-ex, .g-verdict { color: var(--c-muted); font-size: var(--text-xs); }

.none { padding: var(--space-md) 0; border-top: var(--rule-bar) solid var(--c-rule-2); color: var(--c-muted); }
.none .btn { margin-top: var(--space-sm); }
.foot { margin-top: var(--space-xl); padding-top: var(--space-xs); border-top: var(--rule-hair) solid var(--c-rule); color: var(--c-muted); font-size: var(--text-xs); max-width: 80ch; }

/* 版面斷點：彩種欄窄一點 */
@media (max-width: 60rem) {
  .row { grid-template-columns: minmax(0, 1fr) repeat(var(--cols), minmax(9.5rem, 12rem)); gap: 0 var(--space-sm); }
}
/* 手機：標題一行，下面兩個彩種並排（各自是可點的區塊） */
@media (max-width: 40rem) {
  .toolbar { flex-direction: column; }
  /* 主題 chips 在手機上排成一行、可在列內橫向滑動（不會讓整頁橫向捲動） */
  .chips { flex-wrap: nowrap; overflow-x: auto; margin-inline: calc(-1 * var(--space-md)); padding: 0 var(--space-md) 2px; scrollbar-width: none; }
  .chips::-webkit-scrollbar { display: none; }
  .chip { flex: none; }
  .search { flex: none; max-width: none; }
  .game-seg { display: flex; }
  .game-seg button { flex: 1 1 0; }
  .row { grid-template-columns: repeat(var(--cols), minmax(0, 1fr)); gap: var(--space-2xs) var(--space-xs); padding: var(--space-sm) 0; }
  .what { grid-column: 1 / -1; padding: 0; }
  .game { border-left: 0; border-top: var(--rule-hair) solid var(--c-rule); padding: var(--space-xs) 0; }
  .row .game + .game { border-left: var(--rule-hair) solid var(--c-rule); padding-left: var(--space-xs); }
}
@media (pointer: coarse) {
  .search input, .game-seg button, .chip { min-height: 44px; }
  .title { display: inline-block; padding: 6px 0; }
}
</style>
