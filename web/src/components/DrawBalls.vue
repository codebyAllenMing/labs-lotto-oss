<script setup lang="ts">
// 開獎號碼（Almanac）：方形號碼格、IBM Plex Mono。第一區細框；第二區／特別號洋紅實心，前面一條直線隔開，
// 後面有文字標示（不只靠顏色）。樣式在 styles.css 的 .nums。
// size：sm（表格內，不換行）、md（一般）、lg（首頁最新一期）。
import type { GameCode } from '../api'
import { EXTRA_HINT, EXTRA_LABEL, pad2 } from '../format'

withDefaults(defineProps<{ game: GameCode; numbers: number[]; extra: number; size?: 'sm' | 'md' | 'lg'; label?: boolean }>(), {
  size: 'md',
  label: true,
})
</script>

<template>
  <div class="nums balls" :class="size" role="group" :aria-label="`開獎號碼 ${numbers.map(pad2).join(' ')}，${EXTRA_LABEL[game]} ${pad2(extra)}`">
    <span v-for="n in numbers" :key="n" class="n">{{ pad2(n) }}</span>
    <span class="sep" aria-hidden="true" />
    <span class="extra-wrap" :title="EXTRA_HINT[game]">
      <span class="n extra">{{ pad2(extra) }}</span>
      <span v-if="label" class="tag">{{ EXTRA_LABEL[game] }}</span>
    </span>
  </div>
</template>

<style scoped>
.balls { font-size: var(--text-base); }
.balls.sm { font-size: var(--text-xs); gap: 3px; flex-wrap: nowrap; }
.balls.sm .n { width: 2.1em; height: 2.1em; }
.balls.lg { font-size: var(--text-xl); gap: 8px; }
.balls.sm .sep { margin-inline: 2px; }
.extra-wrap { display: inline-flex; align-items: center; gap: var(--space-xs); flex: none; }
.tag { font-size: var(--text-sm); font-weight: 500; color: var(--c-muted); white-space: nowrap; }
.balls.lg .tag { font-size: var(--text-sm); }
/* 手機：最新一期的大號碼縮一階，7 格＋分隔線在 320px 也排得下一行 */
@media (max-width: 40rem) {
  .balls.lg { font-size: var(--text-lg); gap: 5px; }
  .balls.lg .sep { margin-inline: 2px; }
}
@media (max-width: 22rem) {
  .balls.lg { font-size: var(--text-base); gap: 4px; }
}
</style>
