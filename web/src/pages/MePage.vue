<script setup lang="ts">
// 站主專區首頁：/me。只有站主登入後看得到（Cloudflare Access ＋ /api/private/* 的伺服器端驗證）。
// 列出：模擬選號（含待開獎的號碼、自己挑的注單）、有下一期輸出的報表（站主版）、隱藏報表（/x/*）。登出走 Access 的 /cdn-cgi/access/logout。
// 有下一期輸出的策略：pipeline 的 META["private_datasets"]（ml_predict、evolve_overfit）。清單用公開的 /api/reports 找最新一份。
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { api, privateApi, GAMES } from '../api'
import { useAsync } from '../composables/useAsync'
import { useOwner } from '../composables/useOwner'
import { GAME_NAMES } from '../format'
import { orderedSeries, parseSlug } from '../components/report/reportCatalog'
import StateView from '../components/StateView.vue'
import OwnerGate from '../components/OwnerGate.vue'
import Disclaimer from '../components/Disclaimer.vue'

/** 有站主專用資料表（下一期輸出）的策略。 */
const PRIVATE_STRATEGIES = new Set(['ml_predict', 'evolve_overfit'])

const owner = useOwner()
const isOwner = computed(() => owner.state.value === 'owner')
const reports = useAsync(() => (isOwner.value ? api.reports() : Promise.resolve(null)), [isOwner])
const hidden = useAsync(() => (isOwner.value ? privateApi.hiddenList() : Promise.resolve(null)), [isOwner])

const series = computed(() =>
  orderedSeries((reports.data.value ?? []).filter((r) => PRIVATE_STRATEGIES.has(parseSlug(r.slug).strategy))).map((s) => ({
    key: s.key,
    title: s.label ? `${s.title}（${s.label}）` : s.title,
    links: GAMES.flatMap((g) => (s.byGame[g] ? [{ game: g, slug: s.byGame[g].slug, asOf: s.byGame[g].as_of_period }] : [])),
  })),
)
</script>

<template>
  <div class="me">
    <OwnerGate title="站主專區">
      <header class="page-head">
        <h1>站主專區</h1>
        <p class="who">
          <span v-if="owner.email.value">登入身分 <span class="email">{{ owner.email.value }}</span>・</span>
          <a href="/cdn-cgi/access/logout" class="logout">登出</a>
        </p>
      </header>
      <div class="intro">
        <p class="lead">
          這裡只有站主看得到：各方法對下一期的輸出、待開獎的測試組合、自己挑的注單和隱藏報表。每個方法的輸出旁邊都附同一方法的往前驗證成績，要和理論值、電腦隨機一起看；這些是方法的輸出，不是推薦號碼。
        </p>
        <Disclaimer />
      </div>

      <div class="blocks">
        <section class="sheet" aria-labelledby="me-sim">
          <header class="sheet-head"><h2 id="me-sim">模擬選號</h2></header>
          <p class="desc">待開獎的測試組合（各方法 5 注，附往前驗證成績）、自己挑的注單和完整注單紀錄。</p>
          <p class="go">
            <RouterLink v-for="g in GAMES" :key="g" :to="{ path: '/me/sim', query: { game: g } }" class="btn">{{ GAME_NAMES[g] }}</RouterLink>
          </p>
        </section>

        <section class="sheet" aria-labelledby="me-reports">
          <header class="sheet-head"><h2 id="me-reports">有下一期輸出的報表</h2></header>
          <StateView :loading="reports.loading.value && !reports.data.value" :error="reports.error.value" :empty="!series.length" empty-text="目前沒有這類報表。">
            <ul class="rows">
              <li v-for="s in series" :key="s.key" class="row">
                <span class="row-title">{{ s.title }}</span>
                <span class="row-links">
                  <RouterLink v-for="l in s.links" :key="l.slug" :to="`/me/reports/${l.slug}`" class="row-link">
                    {{ GAME_NAMES[l.game] }}<span v-if="l.asOf" class="muted xs">截至 <span class="num">{{ l.asOf }}</span></span>
                  </RouterLink>
                </span>
              </li>
            </ul>
          </StateView>
          <p class="sheet-foot">站主版和公開版是同一份報表，只多了下一期輸出；公開版只寫「另有下一期輸出」。</p>
        </section>

        <section class="sheet" aria-labelledby="me-hidden">
          <header class="sheet-head"><h2 id="me-hidden">隱藏報表</h2></header>
          <StateView :loading="hidden.loading.value && !hidden.data.value" :error="hidden.error.value" :empty="!hidden.data.value?.length" empty-text="目前沒有隱藏報表。">
            <ul class="rows">
              <li v-for="h in hidden.data.value ?? []" :key="h.key" class="row">
                <span class="row-title"><span class="num">/x/{{ h.key }}</span> <span class="muted xs">{{ h.strategy }}</span></span>
                <span class="row-links">
                  <RouterLink
                    v-for="(g, i) in h.games" :key="g" class="row-link"
                    :to="{ path: `/x/${h.key}`, query: i === 0 ? {} : { game: g } }"
                  >{{ GAME_NAMES[g] }}</RouterLink>
                </span>
              </li>
            </ul>
          </StateView>
          <p class="sheet-foot">不列在報表清單、首頁和排行榜；網站其他地方也不連到這裡。</p>
        </section>
      </div>
    </OwnerGate>
  </div>
</template>

<style scoped>
.who { overflow-wrap: anywhere; }
.email { font-family: var(--font-mono); color: var(--c-ink-2); }
.logout { display: inline-flex; align-items: center; min-height: 32px; }
.intro { margin-top: var(--space-md); display: flex; flex-direction: column; gap: var(--space-xs); max-width: 44em; }
.lead { color: var(--c-ink-2); }
.blocks { display: flex; flex-direction: column; gap: var(--space-xl); margin-top: var(--space-lg); min-width: 0; }
.desc { color: var(--c-ink-2); font-size: var(--text-sm); }
.go { margin-top: var(--space-sm); display: flex; flex-wrap: wrap; gap: var(--space-sm); }
.rows { list-style: none; margin: 0; padding: 0; }
.row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2xs) var(--space-md); padding: var(--space-xs) 0; }
.row + .row { border-top: var(--rule-hair) solid var(--c-rule); }
.row-title { font: 500 var(--text-base)/1.4 var(--font-display); color: var(--c-ink); min-width: 0; overflow-wrap: anywhere; }
.row-links { display: flex; flex-wrap: wrap; gap: var(--space-2xs) var(--space-md); }
.row-link { display: inline-flex; align-items: baseline; gap: var(--space-2xs); min-height: 32px; padding-top: 6px; white-space: nowrap; }
@media (pointer: coarse) { .row-link, .logout { min-height: 44px; } }
@media (max-width: 40rem) {
  .blocks { gap: var(--space-lg); }
  .row { align-items: flex-start; flex-direction: column; }
}
</style>
