<script setup lang="ts">
// 首頁的單一彩種印刷頁（Almanac sheet）：期別與日期、開獎號碼、開出順序、四個數字、可展開的獎金分配表
import { computed } from 'vue'
import { useIntervalFn, useNow } from '@vueuse/core'
import type { Draw } from '../api'
import { EXTRA_HINT, EXTRA_LABEL, JACKPOT_FLOOR_TEXT, gameName, money, moneyShort, num, pad2, prizePool, weekday } from '../format'
import { DRAW_TIME, DRAW_WEEKDAYS, nextDraw } from '../schedule'
import DrawBalls from './DrawBalls.vue'
import PrizeTable from './PrizeTable.vue'
import AppIcon from './AppIcon.vue'

/** streak：頭獎連續沒人中的期數（含本期）；capped 表示往前查的範圍內全部槓龜，實際可能更多。 */
const props = defineProps<{ draw: Draw; streak?: { n: number; capped: boolean } | null }>()
const jackpot = computed(() => props.draw.prizes.find((p) => p.tier === 1) ?? null)
// 頭獎彩池 = 本期分配 + 前期累積；D1 舊列沒有 last_prize 時是 null，退回顯示「本期頭獎分配」
const pool = computed(() => prizePool(jackpot.value))
// 有人中時實際發出的總額；比彩池多（超過捨去誤差）就是保底補足
const paid = computed(() => {
  const j = jackpot.value
  return j && j.winner_count && j.per_prize != null ? j.per_prize * j.winner_count : null
})
const topped = computed(() => paid.value !== null && pool.value !== null && paid.value - pool.value > 100)
const order = computed(() => props.draw.appear_order.slice(0, props.draw.numbers.length))
const orderExtra = computed(() => props.draw.appear_order[props.draw.numbers.length] ?? props.draw.extra)

// 下一期開獎日：用「現在（台北時間）」推算，每分鐘更新一次；只看例行開獎日，特殊安排在下方註明
const now = useNow({ scheduler: (cb) => useIntervalFn(cb, 60_000) })
const next = computed(() => nextDraw(props.draw.game, now.value, props.draw.draw_date))
const WD = ['日', '一', '二', '三', '四', '五', '六']
const routine = computed(() => `週${DRAW_WEEKDAYS[props.draw.game].map((d) => WD[d]).join('、')}`)
</script>

<template>
  <section class="sheet draw" :aria-label="`${gameName(draw.game)}第 ${draw.period} 期`">
    <header class="head">
      <h2>{{ gameName(draw.game) }}</h2>
      <p class="issue">第 <span class="num">{{ draw.period }}</span> 期</p>
      <p class="date"><time :datetime="draw.draw_date" class="num">{{ draw.draw_date }}</time> 週{{ weekday(draw.draw_date) }}</p>
    </header>

    <DrawBalls :game="draw.game" :numbers="draw.numbers" :extra="draw.extra" size="lg" />

    <p class="order">
      <span class="grp"><span class="label">開出順序</span> <span class="num">{{ order.map(pad2).join(' ') }}</span></span>
      <span class="grp"><span class="label">{{ EXTRA_LABEL[draw.game] }}</span> <span class="num">{{ pad2(orderExtra) }}</span></span>
    </p>

    <dl class="figs">
      <div>
        <dt class="label">銷售額</dt>
        <dd class="figure" :title="money(draw.sell_amount)">{{ moneyShort(draw.sell_amount) }}</dd>
      </div>
      <div>
        <dt class="label">各獎彩池合計</dt>
        <dd class="figure" :title="money(draw.total_amount)">{{ moneyShort(draw.total_amount) }}</dd>
      </div>
      <div v-if="jackpot && pool !== null">
        <dt class="label">頭獎彩池</dt>
        <dd class="figure" :title="money(pool)">{{ moneyShort(pool) }}</dd>
      </div>
      <div v-else-if="jackpot">
        <dt class="label">本期頭獎分配</dt>
        <dd class="figure" :title="money(jackpot.prize)">{{ moneyShort(jackpot.prize) }}</dd>
      </div>
      <div v-if="jackpot">
        <template v-if="jackpot.winner_count">
          <dt class="label">頭獎中獎</dt>
          <dd class="figure">{{ num(jackpot.winner_count) }} 注</dd>
        </template>
        <template v-else>
          <dt class="label">頭獎連續槓龜</dt>
          <dd class="figure">{{ streak ? `${streak.n}${streak.capped ? '+' : ''}` : '1' }} 期</dd>
        </template>
      </div>
    </dl>

    <div v-if="jackpot && pool !== null" class="pool">
      <p class="pool-line">
        <template v-if="jackpot.winner_count">
          頭獎 <span class="num">{{ num(jackpot.winner_count) }}</span> 注，每注 <span class="num">{{ money(jackpot.per_prize) }}</span>
          <template v-if="topped">（彩池不足，以保底 {{ JACKPOT_FLOOR_TEXT[draw.game] }}元計算）</template>
        </template>
        <template v-else>沒人中，滾入下一期</template>
      </p>
      <p class="pool-note">
        彩池＝本期分配 <span class="num">{{ moneyShort(jackpot.prize) }}</span>＋前期累積 <span class="num">{{ moneyShort(jackpot.last_prize) }}</span>。頭獎有人中時保底 {{ JACKPOT_FLOOR_TEXT[draw.game] }}元
      </p>
    </div>

    <details class="prizes">
      <summary>
        <span>獎金分配表</span>
        <AppIcon name="chevron" class="chev" />
      </summary>
      <PrizeTable :prizes="draw.prizes" :game="draw.game" />
    </details>

    <p class="sheet-foot">{{ EXTRA_HINT[draw.game] }}</p>

    <!-- 下一期：和本期資訊分開，放在最底下、灰字、不用強調色，避免看成本期的日期 -->
    <footer class="next" :aria-label="`${gameName(draw.game)}下一期開獎`">
      <p class="next-line">
        <span class="label">下一期開獎</span>
        <span class="next-when">
          <template v-if="next.today">今天 </template>
          <time :datetime="`${next.date}T${DRAW_TIME}+08:00`" class="num">{{ next.date }}</time>（週{{ weekday(next.date) }}）<span class="num">{{ DRAW_TIME }}</span>
          <template v-if="next.pending">・已開獎，資料更新中</template>
        </span>
      </p>
      <p class="next-note">依例行開獎日（{{ routine }}）推算；春節等特殊安排以官方公告為準</p>
    </footer>
  </section>
</template>

<style scoped>
.head { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--space-2xs) var(--space-md); padding-bottom: var(--space-sm); margin-bottom: var(--space-md); border-bottom: var(--rule-hair) solid var(--c-rule); }
.head h2 { font-size: var(--text-xl); }
.issue, .date { font-size: var(--text-sm); color: var(--c-muted); white-space: nowrap; }
.issue .num, .date .num { color: var(--c-ink); }
.date { margin-left: auto; }

.order { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--space-2xs) var(--space-md); margin-top: var(--space-sm); font-size: var(--text-sm); color: var(--c-ink-2); }
.order .grp { white-space: nowrap; }
.order .label { font-size: var(--text-xs); margin-right: var(--space-2xs); }

.figs { display: grid; grid-template-columns: repeat(4, minmax(0, auto)); justify-content: space-between; gap: var(--space-md) var(--space-lg); margin: var(--space-lg) 0 0; padding-top: var(--space-sm); border-top: var(--rule-hair) solid var(--c-rule); }
.figs > div { min-width: 0; }
.figs dt { font-size: var(--text-xs); white-space: nowrap; }
.figs dd { margin: var(--space-2xs) 0 0; font-size: var(--text-xl); white-space: nowrap; }

.pool { margin-top: var(--space-sm); }
.pool-line { font-size: var(--text-sm); color: var(--c-ink-2); }
.pool-line .num { color: var(--c-ink); }
/* 「1,730 萬」整段不拆行（「萬」不會單獨掉到下一行） */
.pool-line .num, .pool-note .num { white-space: nowrap; }
.pool-note { margin-top: var(--space-2xs); font-size: var(--text-xs); color: var(--c-muted); }

.prizes { margin-top: var(--space-md); border-top: var(--rule-hair) solid var(--c-rule); }
.prizes summary {
  display: flex; align-items: center; justify-content: space-between; gap: var(--space-sm);
  min-height: 40px; cursor: pointer; list-style: none; white-space: nowrap;
  font: 500 var(--text-sm)/1 var(--font-display); color: var(--c-ink);
}
.prizes summary::-webkit-details-marker { display: none; }
.chev { color: var(--c-muted); transition: transform 120ms ease; }
.prizes[open] .chev { transform: rotate(180deg); }
.prizes[open] summary { border-bottom: var(--rule-hair) solid var(--c-rule); }
@media (hover: hover) { .prizes summary:hover .chev { color: var(--c-ink); } }
@media (pointer: coarse) { .prizes summary { min-height: 44px; } }

.sheet-foot { margin-top: 0; }

/* 下一期：細線隔開的獨立一列，全部灰字（日期用 ink-2 而非 ink），字級比本期小，沒有強調色 */
.next { margin-top: var(--space-sm); padding-top: var(--space-xs); border-top: var(--rule-hair) solid var(--c-rule); color: var(--c-muted); }
.next-line { display: flex; flex-wrap: wrap; align-items: baseline; gap: var(--space-2xs) var(--space-sm); font-size: var(--text-sm); }
.next-line .label { font-size: var(--text-xs); }
.next-when { color: var(--c-ink-2); white-space: nowrap; }
.next-note { margin-top: var(--space-2xs); font-size: var(--text-xs); }

/* 手機：號碼格依螢幕寬度縮放，7 格固定排成一行；第二區／特別號的文字標示放到那一格正下方 */
@media (max-width: 40rem) {
  .draw :deep(.balls.lg) { flex-wrap: nowrap; align-items: flex-start; font-size: min(var(--text-lg), calc((100vw - 108px) / 15.75)); }
  .draw :deep(.balls.lg .sep) { align-self: auto; height: 2.25em; }
  .draw :deep(.balls.lg .extra-wrap) { flex-direction: column; gap: 2px; }
  .draw :deep(.balls.lg .tag) { font-size: var(--text-xs); line-height: 1.3; }
  .date { margin-left: 0; flex-basis: 100%; }
  .head h2 { font-size: var(--text-lg); }
  .figs { grid-template-columns: repeat(2, minmax(0, 1fr)); justify-content: stretch; gap: var(--space-sm) var(--space-md); }
  .figs dd { font-size: var(--text-lg); }
  /* 說明小字在手機上至少 14px */
  .pool-note, .next-note { font-size: var(--text-sm); line-height: 1.6; }
}
</style>
