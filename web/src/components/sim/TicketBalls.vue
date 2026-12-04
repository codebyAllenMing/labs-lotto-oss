<script setup lang="ts">
// 一注測試組合（模擬選號）：方形號碼格，樣式沿用 styles.css 的 .nums。
// 有傳 draw（已對獎）時標出中的號碼：第一區中了 → 墨色實心；威力彩第二區中了 → 洋紅實心、沒中 → 洋紅細框；
// 大樂透特別號落在這 6 個裡 → 洋紅粗框。不只靠顏色：aria-label 會寫出中了哪些。
// 沒有 draw（待開獎）：第二區照開獎號碼的樣式（洋紅實心）。
import { computed } from 'vue'
import type { GameCode } from '../../api'
import { pad2 } from '../../format'

const props = defineProps<{ game: GameCode; numbers: number[]; extra: number | null; draw?: { numbers: number[]; extra: number } | null }>()

const settled = computed(() => !!props.draw)
const mainHit = (n: number) => !!props.draw && props.draw.numbers.includes(n)
const special = (n: number) => !!props.draw && props.game === 'lotto649' && props.draw.extra === n
const extraHit = computed(() => !!props.draw && props.extra !== null && props.draw.extra === props.extra)
const label = computed(() => {
  const nums = props.numbers.map(pad2).join(' ')
  const ex = props.extra !== null ? `，第二區 ${pad2(props.extra)}` : ''
  if (!props.draw) return `測試組合 ${nums}${ex}`
  const hits = props.numbers.filter(mainHit).map(pad2)
  const sp = props.numbers.some(special) ? '，含特別號' : ''
  const exh = props.extra !== null ? (extraHit.value ? '，第二區中' : '，第二區沒中') : ''
  return `測試組合 ${nums}${ex}；中 ${hits.length} 個${hits.length ? `（${hits.join(' ')}）` : ''}${sp}${exh}`
})
</script>

<template>
  <div class="nums ticket" :class="{ settled }" role="group" :aria-label="label">
    <span
      v-for="n in numbers" :key="n" class="n"
      :class="{ hit: mainHit(n), sp: special(n) }"
      :title="special(n) ? '特別號' : undefined"
    >{{ pad2(n) }}</span>
    <template v-if="extra !== null">
      <span class="sep" aria-hidden="true" />
      <span class="n extra" :class="{ miss: settled && !extraHit }" title="第二區">{{ pad2(extra) }}</span>
    </template>
  </div>
</template>

<style scoped>
.ticket { font-size: var(--text-sm); gap: 4px; flex-wrap: nowrap; }
.ticket .n { width: 2.15em; height: 2.15em; }
.ticket .sep { margin-inline: 2px; }
.ticket .n.hit { background: var(--c-ink); border-color: var(--c-ink); color: var(--c-sheet); }
.ticket .n.sp { box-shadow: inset 0 0 0 2px var(--c-accent); }
.ticket .n.hit.sp { box-shadow: inset 0 0 0 2px var(--c-accent), inset 0 0 0 3px var(--c-sheet); }
.ticket .n.extra.miss { background: var(--c-sheet); color: var(--c-accent); border-color: var(--c-accent); }
@media (max-width: 22.5rem) { .ticket { font-size: var(--text-xs); gap: 3px; } }
</style>
