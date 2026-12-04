<script setup lang="ts">
// 報表的頁首與開場（ReportPage、隱藏報表頁 HiddenReportPage 共用）：
// 標題（「策略｜彩種｜截至期別」第一段當 h1，其餘放旁邊一行小字）、說明、免責聲明；右側一張小定義表：彩種、類型、截至期別、發布時間、參數。
// 說明：第一段（重點）直接顯示、字大一點；其餘段落收在「看完整說明」裡（格式見 description.ts）。
//   手機一律收合；桌面只有很短（< 120 字）時預設展開。免責聲明（Disclaimer）一直在外面。
// 手機：定義表改成收合的「報表資訊」，放在說明下面。
// slot side：放在標題列右側（例如彩種切換）。
import { computed } from 'vue'
import { useMediaQuery } from '@vueuse/core'
import type { ReportDetail } from '../../../functions/api/types'
import { dateTime, gameName, kindName } from '../../format'
import Disclaimer from '../Disclaimer.vue'
import AppIcon from '../AppIcon.vue'
import { parseDescription } from './description'

const props = defineProps<{ report: ReportDetail }>()
const narrow = useMediaQuery('(max-width: 40rem)')
const params = computed(() =>
  Object.entries(props.report.params ?? {}).map(([k, v]) => ({ k, v: typeof v === 'object' ? JSON.stringify(v) : String(v) })),
)
// 窄螢幕才不會斷在分隔線上
const heading = computed(() => {
  const [main, ...rest] = (props.report.title ?? '').split('｜').map((x) => x.trim()).filter(Boolean)
  return { main: main ?? '', rest: rest.join('，') }
})
const METHOD = '回測方式：每期只用之前的資料選號，不會用到當期或之後的開獎結果。'
const desc = computed(() => parseDescription(props.report.description))
const method = computed(() => (props.report.kind === 'backtest' ? METHOD : ''))
const hasMore = computed(() => desc.value.rest.length > 0 || !!method.value)
const openMore = computed(() => !narrow.value && desc.value.restChars + method.value.length < 120)
</script>

<template>
  <header class="page-head">
    <h1>{{ heading.main }}</h1>
    <div v-if="$slots.side" class="head-side">
      <slot name="side" />
      <p v-if="heading.rest">{{ heading.rest }}</p>
    </div>
    <p v-else-if="heading.rest">{{ heading.rest }}</p>
  </header>
  <div class="intro">
    <div class="prose">
      <div v-if="desc.lead.length" class="lead">
        <template v-for="(b, i) in desc.lead" :key="i">
          <p v-if="b.type === 'p'">{{ b.text }}</p>
          <ul v-else><li v-for="(it, j) in b.items" :key="j">{{ it }}</li></ul>
        </template>
      </div>
      <details v-if="hasMore" class="disclosure more" :open="openMore">
        <summary><span>看完整說明</span><AppIcon name="chevron" class="chev" /></summary>
        <div class="more-body">
          <template v-for="(b, i) in desc.rest" :key="i">
            <p v-if="b.type === 'p'">{{ b.text }}</p>
            <ul v-else><li v-for="(it, j) in b.items" :key="j">{{ it }}</li></ul>
          </template>
          <p v-if="method" class="method">{{ method }}</p>
        </div>
      </details>
      <div class="caution"><Disclaimer /></div>
    </div>
    <details v-if="narrow" class="disclosure meta-box">
      <summary><span>報表資訊</span><AppIcon name="chevron" class="chev" /></summary>
      <dl class="meta">
        <div><dt>彩種</dt><dd>{{ gameName(report.game) }}</dd></div>
        <div><dt>類型</dt><dd>{{ kindName(report.kind) }}</dd></div>
        <div><dt>截至期別</dt><dd class="num">{{ report.as_of_period ?? '—' }}</dd></div>
        <div><dt>發布時間</dt><dd class="num">{{ dateTime(report.published_at) }}</dd></div>
        <div>
          <dt>參數</dt>
          <dd v-if="params.length" class="params">
            <span v-for="p in params" :key="p.k" class="param">{{ p.k }} <span class="num">{{ p.v }}</span></span>
          </dd>
          <dd v-else class="muted">無</dd>
        </div>
      </dl>
    </details>
    <dl v-else class="meta">
      <div><dt>彩種</dt><dd>{{ gameName(report.game) }}</dd></div>
      <div><dt>類型</dt><dd>{{ kindName(report.kind) }}</dd></div>
      <div><dt>截至期別</dt><dd class="num">{{ report.as_of_period ?? '—' }}</dd></div>
      <div><dt>發布時間</dt><dd class="num">{{ dateTime(report.published_at) }}</dd></div>
      <div>
        <dt>參數</dt>
        <dd v-if="params.length" class="params">
          <span v-for="p in params" :key="p.k" class="param">{{ p.k }} <span class="num">{{ p.v }}</span></span>
        </dd>
        <dd v-else class="muted">無</dd>
      </div>
    </dl>
  </div>
</template>

<style scoped>
.page-head h1 { max-width: 28em; }
.head-side { display: flex; flex-wrap: wrap; align-items: center; gap: var(--space-xs) var(--space-md); }
.intro { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 22rem); gap: var(--space-lg) var(--space-2xl); align-items: start; margin: var(--space-lg) 0 var(--space-xl); }
.prose { max-width: 65ch; display: flex; flex-direction: column; gap: var(--space-sm); }

/* 重點：比內文大一級、一般字重、行距寬一點 */
.lead { display: flex; flex-direction: column; gap: var(--space-xs); font-size: var(--text-lg); line-height: 1.7; color: var(--c-ink); }

/* 收合區（看完整說明、報表資訊）：細線上下、標題列一行，和開獎卡的「獎金分配表」同一種樣子 */
.disclosure { border-top: var(--rule-hair) solid var(--c-rule); border-bottom: var(--rule-hair) solid var(--c-rule); }
.disclosure summary {
  display: flex; align-items: center; justify-content: space-between; gap: var(--space-sm);
  min-height: 40px; cursor: pointer; list-style: none; white-space: nowrap;
  font: 500 var(--text-sm)/1 var(--font-display); color: var(--c-ink);
}
.disclosure summary::-webkit-details-marker { display: none; }
.chev { color: var(--c-muted); transition: transform 120ms ease; flex: none; }
.disclosure[open] .chev { transform: rotate(180deg); }
@media (hover: hover) { .disclosure summary:hover .chev { color: var(--c-ink); } }
@media (pointer: coarse) { .disclosure summary { min-height: 44px; } }

.more-body { display: flex; flex-direction: column; gap: var(--space-sm); padding: var(--space-2xs) 0 var(--space-md); line-height: 1.7; color: var(--c-ink-2); }
.lead ul, .more-body ul { margin: 0; padding-left: 1.2em; list-style: none; }
.lead li, .more-body li { position: relative; }
.lead li::before, .more-body li::before { content: '・'; position: absolute; left: -1.2em; width: 1.2em; text-align: center; color: var(--c-muted); }
.lead li + li, .more-body li + li { margin-top: var(--space-2xs); }
.method { color: var(--c-muted); }
.caution { font-size: var(--text-sm); }
.more + .caution { padding-top: 0; }
.lead + .caution { padding-top: var(--space-sm); border-top: var(--rule-hair) solid var(--c-rule); }

.meta { margin: 0; border-top: var(--rule-bar) solid var(--c-rule-2); font-size: var(--text-sm); }
.meta > div { display: grid; grid-template-columns: 5.5em minmax(0, 1fr); gap: var(--space-sm); align-items: baseline; padding: var(--space-xs) 0; border-bottom: var(--rule-hair) solid var(--c-rule); }
.meta dt { color: var(--c-muted); white-space: nowrap; }
.meta dd { margin: 0; color: var(--c-ink); min-width: 0; overflow-wrap: anywhere; }
.params { display: flex; flex-wrap: wrap; gap: 2px var(--space-md); }
.param { white-space: nowrap; }
.meta-box .meta { border-top: 0; }
.meta-box .meta > div:last-child { border-bottom: 0; }

@media (max-width: 60rem) {
  .intro { grid-template-columns: minmax(0, 1fr); margin: var(--space-md) 0 var(--space-lg); }
}
@media (max-width: 40rem) {
  .intro { gap: var(--space-sm); }
  .lead { font-size: 1.0625rem; line-height: 1.75; }
  .more-body { font-size: var(--text-base); line-height: 1.75; }
  .meta { font-size: var(--text-base); }
}
</style>
