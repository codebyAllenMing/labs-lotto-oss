<script setup lang="ts">
// 隱藏報表（站主專區）：/x/:key。代號 → 策略的對應由 GET /api/private/hidden 提供（不放在公開的程式裡）。
// 和報表頁一樣的頁首與內容（ReportIntro + ReportView），但沒有麵包屑、沒有上一份／下一份，網站任何地方都不連到這裡；
// 標題列右側切換彩種（預設對應表 games 的第一個）。robots noindex 由路由（meta.private）加上。
import { computed, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { privateApi, type GameCode } from '../api'
import { useAsync } from '../composables/useAsync'
import { useOwner } from '../composables/useOwner'
import { GAME_NAMES } from '../format'
import StateView from '../components/StateView.vue'
import OwnerGate from '../components/OwnerGate.vue'
import ReportView from '../components/report/ReportView.vue'
import ReportIntro from '../components/report/ReportIntro.vue'
import NotFoundPage from './NotFoundPage.vue'

const props = defineProps<{ hkey: string }>()
const route = useRoute()
const router = useRouter()
const owner = useOwner()
const list = useAsync(() => (owner.state.value === 'owner' ? privateApi.hiddenList() : Promise.resolve(null)), [owner.state])
const entry = computed(() => list.data.value?.find((h) => h.key === props.hkey) ?? null)
const unknownKey = computed(() => !!list.data.value && !entry.value)
const game = computed<GameCode | null>(() => {
  const e = entry.value
  if (!e) return null
  const q = route.query.game
  return typeof q === 'string' && (e.games as string[]).includes(q) ? (q as GameCode) : e.games[0]
})
function setGame(g: GameCode) {
  if (!entry.value) return
  // 預設彩種不放進網址；換彩種用 replace，上一頁不會一格一格退回去
  router.replace({ query: { ...route.query, game: g === entry.value.games[0] ? undefined : g } })
}
const report = useAsync(
  () => (entry.value && game.value ? privateApi.hidden(entry.value.strategy, game.value) : Promise.resolve(null)),
  [() => props.hkey, game],
)

// 分頁標題：報表名稱＋彩種
watchEffect(() => {
  const d = report.data.value
  if (d && game.value) document.title = `${d.title.split('｜')[0].trim()}｜${GAME_NAMES[game.value]}｜Labs-Lotto`
})
</script>

<template>
  <NotFoundPage v-if="unknownKey" />
  <div v-else class="report-page">
  <OwnerGate title="報表">
    <StateView
      :loading="!report.data.value && !list.error.value && !report.error.value"
      :error="list.error.value ?? report.error.value" :empty="!report.data.value"
    >
      <article v-if="report.data.value && entry" class="report" :aria-busy="report.loading.value">
        <ReportIntro :report="report.data.value">
          <template #side>
            <div class="seg" role="radiogroup" aria-label="彩種">
              <button v-for="g in entry.games" :key="g" type="button" role="radio" :aria-checked="game === g" @click="setGame(g)">
                {{ GAME_NAMES[g] }}
              </button>
            </div>
          </template>
        </ReportIntro>
        <ReportView :key="report.data.value.slug" :report="report.data.value" />
      </article>
    </StateView>
  </OwnerGate>
  </div>
</template>
