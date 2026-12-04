<script setup lang="ts">
// 全站外框（Almanac）：
// 桌面：一排——站名、六個導覽、右側深淺色。（彩種切換放在各頁標題旁。）
// 手機（< 60rem）：第一排站名＋深淺色；第二排六個導覽平均分寬（不收進漢堡選單，六個短連結放得下 360px）。
// 頁尾：免責聲明（每頁都有）＋資料更新時間＋「關於」與不顯眼的「站主」（→ /me，站主專區，要登入）。
// 隱藏報表 /x/* 網站任何地方都不連。
import { RouterLink, useRoute } from 'vue-router'
import Disclaimer from '../components/Disclaimer.vue'
import AppIcon from '../components/AppIcon.vue'
import DataStatus from '../components/DataStatus.vue'
import { useTheme } from '../composables/useTheme'

const { cycle, label, mode } = useTheme()
const links = [
  { to: '/', text: '最新開獎' },
  { to: '/history', text: '歷史' },
  { to: '/reports', text: '報表' },
  { to: '/sim', text: '模擬選號' },
  { to: '/learn', text: '學習' },
  { to: '/about', text: '關於' },
]
const route = useRoute()
const isActive = (to: string) => (to === '/' ? route.path === '/' : route.path.startsWith(to))
</script>

<template>
  <div class="app">
    <header class="app-header">
      <div class="container bar">
        <RouterLink to="/" class="brand" aria-label="Labs-Lotto 首頁">Labs-Lotto</RouterLink>
        <nav class="nav" aria-label="主要導覽">
          <RouterLink v-for="l in links" :key="l.to" :to="l.to" :aria-current="isActive(l.to) ? 'page' : undefined">{{ l.text }}</RouterLink>
        </nav>
        <div class="tools">
          <button class="icon-btn" type="button" :title="`深淺色：${label}（點一下切換）`" :aria-label="`深淺色：${label}`" @click="cycle">
            <AppIcon :name="mode === 'dark' ? 'moon' : mode === 'light' ? 'sun' : 'auto'" />
          </button>
        </div>
      </div>
    </header>
    <main class="app-main container"><slot /></main>
    <footer class="app-footer">
      <div class="container foot">
        <Disclaimer />
        <div class="foot-side">
          <DataStatus />
          <nav class="foot-links" aria-label="頁尾連結">
            <RouterLink to="/about">關於</RouterLink>
            <RouterLink to="/me" class="owner" rel="nofollow">站主</RouterLink>
          </nav>
          <p class="copyright">© 2026 Allen Ming. All rights reserved.</p>
        </div>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.app { min-height: 100dvh; display: flex; flex-direction: column; }
.app-header { background: var(--c-paper); border-bottom: var(--rule-hair) solid var(--c-ink); position: sticky; top: 0; z-index: 100; }
.bar { display: flex; align-items: stretch; gap: var(--space-lg); min-height: 56px; }
.brand {
  display: inline-flex; align-items: center; white-space: nowrap; text-decoration: none;
  font: 600 var(--text-lg)/1 var(--font-display); letter-spacing: var(--tracking-display); color: var(--c-ink);
}
.nav { display: flex; align-items: stretch; gap: var(--space-2xs); }
.nav a {
  display: inline-flex; align-items: center; padding: 0 var(--space-sm); white-space: nowrap; text-decoration: none;
  font: 500 var(--text-sm)/1 var(--font-display); color: var(--c-muted);
  box-shadow: inset 0 -2px 0 transparent; transition: color 120ms ease, box-shadow 120ms ease;
}
@media (hover: hover) { .nav a:hover { color: var(--c-ink); } }
.nav a[aria-current='page'] { color: var(--c-ink); box-shadow: inset 0 -2px 0 var(--c-accent); }
.tools { margin-left: auto; display: flex; align-items: center; gap: var(--space-xs); }

.app-main { flex: 1; padding-top: var(--space-xl); padding-bottom: var(--space-3xl); min-width: 0; }

.app-footer { background: var(--c-paper-2); border-top: var(--rule-bar) solid var(--c-rule-2); }
.foot-side { display: flex; flex-direction: column; align-items: flex-end; gap: var(--space-2xs); }
.foot-links { display: flex; gap: var(--space-md); }
.foot-links a { display: inline-flex; align-items: center; min-height: 32px; color: var(--c-muted); text-decoration-color: var(--c-rule); }
@media (hover: hover) { .foot-links a:hover { color: var(--c-ink); } }
.foot-links .owner { font-size: var(--text-xs); }
.copyright { margin: 0; font-size: var(--text-xs); color: var(--c-muted); }
@media (pointer: coarse) { .foot-links a { min-height: 44px; } }
.foot { display: flex; flex-wrap: wrap; justify-content: space-between; gap: var(--space-xs) var(--space-xl); padding-top: var(--space-md); padding-bottom: calc(var(--space-lg) + env(safe-area-inset-bottom)); font-size: var(--text-sm); color: var(--c-muted); }

@media (max-width: 60rem) {
  .bar { flex-wrap: wrap; gap: 0 var(--space-sm); min-height: 0; }
  .brand { min-height: 52px; }
  .tools { min-height: 52px; }
  .nav { order: 3; flex: 1 0 100%; gap: 0; margin-inline: calc(-1 * var(--gutter)); border-top: var(--rule-hair) solid var(--c-rule); }
  .nav a { flex: 1; justify-content: center; min-height: 44px; padding: 0 var(--space-2xs); font-size: var(--text-base); }
  .nav a + a { border-left: var(--rule-hair) solid var(--c-rule); }
  .app-main { padding-top: var(--space-lg); padding-bottom: var(--space-2xl); }
  .foot-side { align-items: flex-start; }
}
@media (max-width: 24rem) {
  .nav a { font-size: var(--text-sm); }
}
</style>
