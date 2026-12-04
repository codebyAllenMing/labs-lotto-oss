<script setup lang="ts">
// 站主專區的單份報表：/me/reports/:slug，GET /api/private/reports/:slug（含站主專用的資料表，例如各方法對下一期的輸出）。
// 紅線（README）：下一期輸出和同一方法的往前驗證成績在同一份報表裡（ReportView 依 charts 全部列出）；
// 頁首的 ReportIntro 有免責聲明「開獎為隨機…」。沒有上一份／下一份，麵包屑回站主專區。
import { computed, watchEffect } from 'vue'
import { RouterLink } from 'vue-router'
import { privateApi } from '../api'
import { useAsync } from '../composables/useAsync'
import { useOwner } from '../composables/useOwner'
import { gameName } from '../format'
import StateView from '../components/StateView.vue'
import OwnerGate from '../components/OwnerGate.vue'
import AppIcon from '../components/AppIcon.vue'
import ReportView from '../components/report/ReportView.vue'
import ReportIntro from '../components/report/ReportIntro.vue'
import NotFoundPage from './NotFoundPage.vue'

const props = defineProps<{ slug: string }>()
const owner = useOwner()
const report = useAsync(
  () => (owner.state.value === 'owner' ? privateApi.report(props.slug) : Promise.resolve(null)),
  [() => props.slug, owner.state],
)
const notFound = computed(() => /找不到這份報表|slug 格式不正確|HTTP 404/.test(report.error.value ?? ''))
const heading = computed(() => (report.data.value?.title ?? '').split('｜')[0].trim())

watchEffect(() => {
  const t = report.data.value?.title
  if (t) document.title = `${t.split('｜')[0].trim()}｜${gameName(report.data.value?.game)}｜站主｜Labs-Lotto`
})
</script>

<template>
  <NotFoundPage v-if="notFound" heading="找不到這份報表" lead="這份報表可能已經被新一期的版本取代。回站主專區看最新的清單。" />
  <div v-else class="report-page">
    <OwnerGate title="報表">
      <StateView :loading="!report.data.value && !report.error.value" :error="report.error.value">
        <article v-if="report.data.value" class="report">
          <nav class="crumbs" aria-label="目前位置">
            <ol>
              <li><RouterLink to="/me" class="crumb-back"><AppIcon name="chevron" class="chev" />站主專區</RouterLink></li>
              <li aria-current="page"><span>{{ heading }}</span></li>
            </ol>
          </nav>
          <p class="owner-note small">
            站主版：含各方法對下一期的輸出，旁邊的往前驗證成績要一起看。
            <RouterLink :to="`/reports/${report.data.value.slug}`">看公開版</RouterLink>
          </p>
          <ReportIntro :report="report.data.value" />
          <ReportView :report="report.data.value" />
        </article>
      </StateView>
    </OwnerGate>
  </div>
</template>

<style scoped>
.crumbs { font: 500 var(--text-sm)/1.2 var(--font-display); margin-bottom: var(--space-xs); }
.crumbs ol { display: flex; align-items: center; min-width: 0; margin: 0; padding: 0; list-style: none; }
.crumbs li { display: flex; align-items: center; min-width: 0; white-space: nowrap; color: var(--c-muted); }
.crumbs li + li::before { content: '›'; padding: 0 var(--space-xs); color: var(--c-muted); }
.crumbs a { display: inline-flex; align-items: center; min-height: 32px; color: var(--c-ink); text-decoration: none; }
@media (hover: hover) { .crumbs a:hover { box-shadow: inset 0 -1px 0 var(--c-accent); } }
.crumbs li[aria-current] { flex: 1; }
.crumbs li[aria-current] span { min-width: 0; overflow: hidden; text-overflow: ellipsis; }
.crumb-back .chev { width: 1em; height: 1em; margin: 0 2px 0 -3px; transform: rotate(90deg); }
.owner-note { margin: 0 0 var(--space-sm); padding: var(--space-xs) var(--space-sm); border-left: var(--rule-bar) solid var(--c-accent); color: var(--c-ink-2); }
.owner-note a { display: inline-block; padding: 2px 0; }
@media (pointer: coarse) { .crumbs a { min-height: 44px; } .owner-note a { padding: 10px 0; } }
</style>
