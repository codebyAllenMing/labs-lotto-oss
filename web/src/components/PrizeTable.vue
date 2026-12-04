<script setup lang="ts">
// 獎金分配表（Almanac 印刷表格）：獎項名用內文字，數字 Plex Mono 靠右；沒人中的列淡化。
// 欄位：獎項／中獎注數／每注獎金／本期分配（prize）／本期彩池（prize + last_prize，只有浮動獎項有）。
// 手機（< 40rem）：「本期分配」欄隱藏，剩四欄，不需要橫向捲動。
// D1 舊列沒有 last_prize 時不顯示彩池欄，退回原本四欄（本期分配）。
import { computed } from 'vue'
import type { Draw, GameCode, Prize } from '../api'
import { FLOATING_TIERS, JACKPOT_FLOOR_TEXT, gameName, money, num, prizePool } from '../format'

const props = defineProps<{ prizes: Draw['prizes']; game: GameCode }>()
const floating = (p: Prize) => FLOATING_TIERS[props.game].includes(p.tier)
const hasPool = computed(() => props.prizes.some((p) => floating(p) && prizePool(p) !== null))
const poolTitle = (p: Prize) => `本期分配 ${money(p.prize)}＋前期累積 ${money(p.last_prize)}`
</script>

<template>
  <div class="table-wrap">
    <table class="plain prize">
      <thead>
        <tr>
          <th>獎項</th>
          <th class="num-r">中獎注數</th>
          <th class="num-r">每注獎金</th>
          <th class="num-r alloc">本期分配</th>
          <th v-if="hasPool" class="num-r">本期彩池</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="p in prizes" :key="p.tier" :class="{ none: !p.winner_count }">
          <td>{{ p.name }}</td>
          <td class="num-r">{{ num(p.winner_count) }}</td>
          <td class="num-r">{{ p.winner_count ? money(p.per_prize) : '—' }}</td>
          <td class="num-r alloc">{{ money(p.prize) }}</td>
          <td v-if="hasPool" class="num-r pool" :title="floating(p) ? poolTitle(p) : '固定獎金，沒有彩池'">
            {{ floating(p) ? money(prizePool(p)) : '—' }}
          </td>
        </tr>
      </tbody>
    </table>
    <p v-if="hasPool" class="note">
      彩池＝本期分配＋前期累積，只有浮動獎項有；沒人中就滾入下一期。{{ gameName(game) }}頭獎有人中時保底 {{ JACKPOT_FLOOR_TEXT[game] }}元。
    </p>
  </div>
</template>

<style scoped>
.none td { color: var(--c-muted); }
.none td.pool { color: var(--c-ink-2); }
.note { margin-top: var(--space-2xs); font-size: var(--text-xs); color: var(--c-muted); }
@media (max-width: 40rem) {
  .alloc { display: none; }
}
</style>
