<script setup lang="ts">
// 歷史開獎（Almanac 印刷登記簿）：彩種（頁首切換）＋日期區間＋期別搜尋；新到舊、遠端分頁；點開看獎金分配。
// ≥ 60rem：sheet 上的原生表格；< 60rem：每期疊成一塊（期別＋日期／號碼），整塊可點開，沒有橫向捲動。
// 彩種、篩選與分頁寫在網址 query（game、from、to、q＝期別、page、size），重新整理或分享連結都還是同一頁；用 replace，不多留上一頁紀錄。
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useMediaQuery } from '@vueuse/core'
import { api, GAMES, type Draw, type DrawList, type GameCode } from '../api'
import { useAsync } from '../composables/useAsync'
import { useGame } from '../composables/useGame'
import { EXTRA_LABEL, gameName, money, num, pad2, weekday } from '../format'
import DrawBalls from '../components/DrawBalls.vue'
import PrizeTable from '../components/PrizeTable.vue'
import StateView from '../components/StateView.vue'
import AppIcon from '../components/AppIcon.vue'
import GameSwitch from '../components/GameSwitch.vue'

const PAGE_SIZES = [20, 50, 100]

const { game } = useGame()
const from = ref('') // 'YYYY-MM-DD'，空字串＝不限
const to = ref('')
const periodText = ref('')
const period = computed(() => {
  const s = periodText.value.trim()
  return /^\d{6,10}$/.test(s) ? Number(s) : null
})
const periodInvalid = computed(() => periodText.value.trim() !== '' && period.value === null)
const filtered = computed(() => from.value !== '' || to.value !== '' || periodText.value.trim() !== '')
const page = reactive({ page: 1, pageSize: 20 })
const wide = useMediaQuery('(min-width: 60rem)')

// ---- 網址 query → 初始狀態 ----
const route = useRoute()
const router = useRouter()
{
  const q = route.query
  const str = (v: unknown) => (typeof v === 'string' ? v : '')
  const date = (v: unknown) => (/^\d{4}-\d{2}-\d{2}$/.test(str(v)) ? str(v) : '')
  if ((GAMES as readonly string[]).includes(str(q.game))) game.value = str(q.game) as GameCode
  from.value = date(q.from)
  to.value = date(q.to)
  periodText.value = str(q.q).slice(0, 12)
  const pg = Number(str(q.page))
  if (Number.isInteger(pg) && pg > 1) page.page = pg
  const size = Number(str(q.size))
  if (PAGE_SIZES.includes(size)) page.pageSize = size
}
// ---- 狀態 → 網址 query（預設值不寫） ----
watch([game, from, to, periodText, () => page.page, () => page.pageSize], () => {
  const query = {
    ...route.query,
    game: game.value,
    from: from.value || undefined,
    to: to.value || undefined,
    q: periodText.value.trim() || undefined,
    page: page.page > 1 ? String(page.page) : undefined,
    size: page.pageSize !== PAGE_SIZES[0] ? String(page.pageSize) : undefined,
  }
  void router.replace({ query })
})

watch([game, from, to, period], () => (page.page = 1))

const list = useAsync<DrawList>(async () => {
  if (period.value !== null) {
    // 期別搜尋：直接查單期；找不到（404）當作 0 筆，其他錯誤（網路、伺服器）照常顯示錯誤
    try {
      return { total: 1, items: [await api.draw(game.value, period.value)] }
    } catch (e) {
      if (e instanceof Error && /找不到這一期|HTTP 404/.test(e.message)) return { total: 0, items: [] }
      throw e
    }
  }
  return api.draws({
    game: game.value,
    from: from.value || undefined,
    to: to.value || undefined,
    limit: page.pageSize,
    offset: (page.page - 1) * page.pageSize,
  })
}, [game, from, to, period, () => page.page, () => page.pageSize])

const items = computed(() => list.data.value?.items ?? [])
const total = computed(() => list.data.value?.total ?? 0)
const pageCount = computed(() => Math.max(1, Math.ceil(total.value / page.pageSize)))
const showPager = computed(() => period.value === null && total.value > 0)
const firstLoad = computed(() => list.loading.value && list.data.value === null)

function clearFilters() {
  from.value = ''
  to.value = ''
  periodText.value = ''
}

// 展開的期別（換頁、換彩種、換篩選後全部收起）
const open = ref<Set<number>>(new Set())
watch(list.data, () => (open.value = new Set()))
function toggle(p: number) {
  const s = new Set(open.value)
  if (s.has(p)) s.delete(p)
  else s.add(p)
  open.value = s
}

// 分頁
const top = ref<HTMLElement | null>(null)
function go(p: number) {
  const next = Math.min(pageCount.value, Math.max(1, Math.round(p)))
  if (next === page.page) return
  page.page = next
  top.value?.scrollIntoView({ block: 'start' })
}
function onPageInput(e: Event) {
  const el = e.target as HTMLInputElement
  const v = Number(el.value)
  if (Number.isFinite(v) && el.value.trim() !== '') go(v)
  el.value = String(page.page)
}
function setPageSize(s: number) {
  page.pageSize = s
  page.page = 1
}

/** 開出順序：前 6 個是第一區（大樂透：前 6 個號碼），第 7 個是第二區／特別號。 */
function orderMain(d: Draw): string {
  return d.appear_order.slice(0, d.numbers.length).map(pad2).join(' ')
}
function orderExtra(d: Draw): string | null {
  const v = d.appear_order[d.numbers.length]
  return v === undefined ? null : pad2(v)
}
</script>

<template>
  <div ref="top" class="history">
    <header class="page-head">
      <h1>{{ gameName(game) }}歷史開獎</h1>
      <div class="head-side">
        <GameSwitch />
        <p v-if="list.data.value">
          {{ filtered ? '符合條件' : '共' }} <span class="num count">{{ num(total) }}</span> 期
        </p>
      </div>
    </header>

    <form class="filters" role="search" aria-label="篩選開獎紀錄" @submit.prevent>
      <label class="field f-date">
        <span class="label">開獎日，從</span>
        <input v-model="from" type="date" class="input num" :max="to || undefined" :disabled="period !== null" />
      </label>
      <label class="field f-date">
        <span class="label">到</span>
        <input v-model="to" type="date" class="input num" :min="from || undefined" :disabled="period !== null" />
      </label>
      <label class="field f-period">
        <span class="label">期別</span>
        <span class="input-wrap">
          <AppIcon name="search" class="lead" />
          <input
            v-model="periodText"
            type="text"
            inputmode="numeric"
            autocomplete="off"
            class="input num"
            placeholder="例如 115000095"
            :aria-invalid="periodInvalid"
            aria-describedby="period-tip"
          />
        </span>
      </label>
      <button v-if="filtered" type="button" class="btn clear" @click="clearFilters">清除條件</button>
      <p id="period-tip" class="tip" :class="{ on: periodInvalid || period !== null }">
        <template v-if="periodInvalid">期別是 6 到 10 位數字。</template>
        <template v-else-if="period !== null">正在查單一期別，日期條件暫時不套用。</template>
      </p>
    </form>

    <StateView :error="list.error.value" :loading="firstLoad">
      <section class="sheet register" :aria-busy="list.loading.value">
        <p v-if="!items.length" class="empty">這個條件下沒有開獎紀錄。</p>

        <!-- 桌機：印刷表格 -->
        <table v-else-if="wide" class="plain reg" :class="{ busy: list.loading.value }">
          <thead>
            <tr>
              <th class="c-period">期別</th>
              <th class="c-date">開獎日</th>
              <th>號碼與{{ EXTRA_LABEL[game] }}</th>
              <th class="num-r">銷售額</th>
              <th class="c-act"><span class="sr-only">獎金分配</span></th>
            </tr>
          </thead>
          <tbody>
            <template v-for="d in items" :key="d.period">
              <tr class="row" :class="{ open: open.has(d.period) }" @click="toggle(d.period)">
                <td class="num c-period">{{ d.period }}</td>
                <td class="c-date"><span class="num">{{ d.draw_date }}</span> <span class="wd">週{{ weekday(d.draw_date) }}</span></td>
                <td><DrawBalls :game="d.game" :numbers="d.numbers" :extra="d.extra" size="sm" :label="false" /></td>
                <td class="num-r">{{ money(d.sell_amount) }}</td>
                <td class="c-act">
                  <button
                    type="button"
                    class="icon-btn chev"
                    :aria-expanded="open.has(d.period)"
                    :aria-controls="`detail-${d.period}`"
                    :aria-label="`第 ${d.period} 期獎金分配`"
                    @click.stop="toggle(d.period)"
                  >
                    <AppIcon name="chevron" />
                  </button>
                </td>
              </tr>
              <tr v-if="open.has(d.period)" :id="`detail-${d.period}`" class="detail-row">
                <td colspan="5">
                  <div class="detail">
                    <dl class="facts">
                      <div>
                        <dt>開出順序</dt>
                        <dd>
                          <span class="num">{{ orderMain(d) }}</span>
                          <span v-if="orderExtra(d)" class="nw">，{{ EXTRA_LABEL[d.game] }} <span class="num">{{ orderExtra(d) }}</span></span>
                        </dd>
                      </div>
                      <div><dt>各獎彩池合計</dt><dd class="num">{{ money(d.total_amount) }}</dd></div>
                    </dl>
                    <PrizeTable :prizes="d.prizes" :game="d.game" />
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>

        <!-- 手機、平板：每期一塊，整塊是展開按鈕 -->
        <ol v-else class="blocks" :class="{ busy: list.loading.value }">
          <li v-for="d in items" :key="d.period" class="draw" :class="{ open: open.has(d.period) }">
            <div class="draw-head">
              <div class="line">
                <button
                  type="button"
                  class="hit num"
                  :aria-expanded="open.has(d.period)"
                  :aria-controls="`detail-${d.period}`"
                  :aria-label="`第 ${d.period} 期，${d.draw_date} 週${weekday(d.draw_date)}，獎金分配`"
                  @click="toggle(d.period)"
                >
                  {{ d.period }}
                </button>
                <span class="date"><span class="num">{{ d.draw_date }}</span> <span class="wd">週{{ weekday(d.draw_date) }}</span></span>
                <span class="sell num">{{ money(d.sell_amount) }}</span>
                <AppIcon name="chevron" class="mark" />
              </div>
              <DrawBalls :game="d.game" :numbers="d.numbers" :extra="d.extra" size="sm" :label="false" />
            </div>
            <div v-if="open.has(d.period)" :id="`detail-${d.period}`" class="detail">
              <dl class="facts">
                <div>
                  <dt>開出順序</dt>
                  <dd>
                    <span class="num">{{ orderMain(d) }}</span>
                    <span v-if="orderExtra(d)" class="nw">，{{ EXTRA_LABEL[d.game] }} <span class="num">{{ orderExtra(d) }}</span></span>
                  </dd>
                </div>
                <div><dt>銷售額</dt><dd class="num">{{ money(d.sell_amount) }}</dd></div>
                <div><dt>各獎彩池合計</dt><dd class="num">{{ money(d.total_amount) }}</dd></div>
              </dl>
              <PrizeTable :prizes="d.prizes" :game="d.game" />
            </div>
          </li>
        </ol>

        <nav v-if="showPager" class="pager" aria-label="分頁">
          <button type="button" class="btn prev" :disabled="page.page <= 1" @click="go(page.page - 1)">上一頁</button>
          <label class="where">
            <span>第</span>
            <input
              :key="page.page"
              type="text"
              inputmode="numeric"
              class="input num page-input"
              :value="page.page"
              aria-label="頁碼"
              @change="onPageInput"
              @keydown.enter.prevent="onPageInput"
            />
            <span>頁，共 <span class="num">{{ num(pageCount) }}</span> 頁</span>
          </label>
          <button type="button" class="btn next" :disabled="page.page >= pageCount" @click="go(page.page + 1)">下一頁</button>
          <div class="size">
            <span id="size-label" class="label">每頁期數</span>
            <div class="seg" role="group" aria-labelledby="size-label">
              <button v-for="s in PAGE_SIZES" :key="s" type="button" class="num" :aria-pressed="page.pageSize === s" @click="setPageSize(s)">{{ s }}</button>
            </div>
          </div>
        </nav>
      </section>
    </StateView>
  </div>
</template>

<style scoped>
.head-side { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-xs) var(--space-md); }
.history { display: flex; flex-direction: column; gap: var(--space-lg); scroll-margin-top: var(--space-3xl); }
.count { color: var(--c-ink); font-weight: 500; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

/* ---------- 篩選：桌機一行，手機直排滿寬 ---------- */
.filters { display: flex; flex-wrap: wrap; align-items: end; gap: var(--space-sm) var(--space-md); }
.field { display: flex; flex-direction: column; gap: var(--space-2xs); min-width: 0; }
.f-date { width: 11.5rem; }
.f-period { width: 14rem; }
.input {
  appearance: none; -webkit-appearance: none; display: block; width: 100%; min-width: 0; height: 40px; margin: 0;
  padding: 0 var(--space-sm); font-size: var(--text-sm); color: var(--c-ink);
  background: var(--c-sheet); border: var(--rule-hair) solid var(--c-muted); border-radius: var(--radius-control);
  transition: border-color 120ms ease;
}
.input::placeholder { color: var(--c-muted); opacity: 1; }
.input:disabled { opacity: 0.5; cursor: not-allowed; }
.input[aria-invalid="true"] { border-color: var(--c-bad); }
@media (hover: hover) { .input:not(:disabled):hover { border-color: var(--c-ink); } }
input[type="date"].input { text-align: left; }
input[type="date"].input::-webkit-date-and-time-value { text-align: left; }
.input-wrap { position: relative; display: block; }
.input-wrap .lead { position: absolute; left: var(--space-sm); top: 50%; transform: translateY(-50%); color: var(--c-muted); pointer-events: none; }
.input-wrap .input { padding-left: calc(var(--space-sm) + 16px + var(--space-xs)); }
.clear { min-height: 40px; }
.tip { flex-basis: 100%; display: none; font-size: var(--text-sm); color: var(--c-muted); }
.tip.on { display: block; }

/* ---------- 登記簿 ---------- */
.register { padding-top: var(--space-xs); }
.empty { padding: var(--space-xl) 0; color: var(--c-muted); }
.busy { opacity: 0.55; transition: opacity 120ms ease; }
.wd { color: var(--c-muted); font-size: var(--text-sm); white-space: nowrap; }

/* 桌機表格 */
.reg { font-size: var(--text-base); }
.reg th { font-size: var(--text-sm); padding-block: var(--space-sm); }
.reg td { vertical-align: middle; padding-block: 6px; }
.reg .c-period { width: 8.5rem; }
.reg .c-date { width: 11rem; white-space: nowrap; }
.reg .c-act { width: 44px; text-align: right; }
.reg .row { cursor: pointer; }
.reg .row.open td { background: var(--c-paper-2); }
@media (hover: hover) {
  .reg .row:hover td { background: var(--c-paper-2); }
}
.reg .row td:first-child { padding-left: var(--space-xs); }
.reg th:first-child { padding-left: var(--space-xs); }
.chev :deep(svg), .mark { transition: transform 140ms ease; }
.chev[aria-expanded="true"] :deep(svg), .draw.open .mark { transform: rotate(180deg); }
.reg .detail-row td { padding: 0; border-top: 0; }
.reg .detail { padding: var(--space-sm) var(--space-lg) var(--space-lg) 8.5rem; }
.reg .detail :deep(.prize) { max-width: 40rem; }

/* 展開的內容：一階紙色（well），裡面只有細線 */
.detail { background: var(--c-paper-2); }
.facts { margin: 0 0 var(--space-sm); display: flex; flex-wrap: wrap; gap: var(--space-2xs) var(--space-xl); font-size: var(--text-sm); }
.facts > div { display: flex; align-items: baseline; gap: var(--space-xs); min-width: 0; }
.facts dt { color: var(--c-muted); font-weight: 500; white-space: nowrap; }
.facts dd { margin: 0; color: var(--c-ink); }
.nw { white-space: nowrap; }

/* 手機、平板：每期一塊 */
.blocks { list-style: none; margin: 0; padding: 0; }
.draw { border-top: var(--rule-hair) solid var(--c-rule); }
.draw:first-child { border-top: 0; }
.draw-head { position: relative; display: grid; gap: var(--space-xs); padding: var(--space-sm) 0; }
.draw.open .draw-head { background: var(--c-paper-2); box-shadow: 0 0 0 100vmax var(--c-paper-2); clip-path: inset(0 calc(var(--space-lg) * -1)); }
.line { display: flex; align-items: baseline; gap: var(--space-sm); min-width: 0; }
.hit { appearance: none; border: 0; background: transparent; padding: 0; margin: 0; cursor: pointer; font-size: var(--text-base); font-weight: 500; color: var(--c-ink); white-space: nowrap; }
/* 按鈕本身也至少 44px 高（負 margin 抵掉，不改變排版）；整塊仍由 ::after 蓋滿 */
.hit { display: inline-flex; align-items: center; min-height: 44px; margin-block: -12px; }
/* 整塊都是點擊區：按鈕的 ::after 蓋滿整塊 */
.hit::after { content: ""; position: absolute; inset: 0; }
.hit:focus-visible { outline: none; }
.hit:focus-visible::after { outline: 2px solid var(--c-focus); outline-offset: 2px; }
.date { white-space: nowrap; }
.sell { margin-left: auto; white-space: nowrap; color: var(--c-ink-2); }
.mark { flex: none; align-self: center; color: var(--c-muted); }
.blocks .detail { margin-inline: calc(var(--space-lg) * -1); padding: 0 var(--space-lg) var(--space-md); }
.blocks .facts { flex-direction: column; }
.blocks .facts dt { min-width: 6em; }
/* 號碼格跟著螢幕寬度放大一點，7 格＋分隔線在 320px 剛好一行 */
.blocks :deep(.balls.sm) { font-size: clamp(0.8125rem, 4.2vw, 1rem); gap: 4px; }

/* ---------- 分頁 ---------- */
.pager { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-sm) var(--space-md); margin-top: var(--space-md); padding-top: var(--space-md); border-top: var(--rule-bar) solid var(--c-rule-2); font-size: var(--text-sm); }
.where { display: inline-flex; align-items: center; gap: var(--space-xs); white-space: nowrap; color: var(--c-ink-2); }
.page-input { width: 4.25rem; height: 36px; text-align: right; }
.size { margin-left: auto; display: inline-flex; align-items: center; gap: var(--space-sm); }
.size .seg button { min-width: 3rem; }

@media (max-width: 60rem) {
  .f-date { flex: 1 1 10rem; width: auto; }
  .f-period { flex: 2 1 14rem; width: auto; }
}

@media (max-width: 40rem) {
  .history { gap: var(--space-md); }
  .filters { display: grid; grid-template-columns: 1fr 1fr; gap: var(--space-sm); }
  .f-period, .clear, .tip { grid-column: 1 / -1; }
  .input, .clear { height: 44px; min-height: 44px; }
  .sell { display: none; }
  .mark { margin-left: auto; }
  .draw.open .draw-head { clip-path: inset(0 calc(var(--space-md) * -1)); }
  .blocks .detail { margin-inline: calc(var(--space-md) * -1); padding-inline: var(--space-md); }
  /* 分頁：上一頁／下一頁各半寬，頁碼和每頁期數各自一行 */
  .pager { display: grid; grid-template-columns: 1fr 1fr; }
  .pager .btn { min-height: 44px; }
  .where { grid-column: 1 / -1; order: 1; }
  .page-input { height: 44px; }
  .size { grid-column: 1 / -1; order: 2; margin-left: 0; justify-content: space-between; }
  .size .seg button { min-height: 44px; min-width: 3.5rem; }
}
@media (max-width: 22rem) {
  .filters { grid-template-columns: 1fr; }
  .f-date { grid-column: 1 / -1; }
}
@media (pointer: coarse) {
  .input, .clear { height: 44px; min-height: 44px; }
  .page-input { height: 44px; }
}
</style>
