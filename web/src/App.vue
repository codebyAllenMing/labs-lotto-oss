<script setup lang="ts">
import { NConfigProvider, NGlobalStyle, NMessageProvider, zhTW, dateZhTW } from 'naive-ui'
import AppLayout from './layouts/AppLayout.vue'
import { useTheme } from './composables/useTheme'
import { navPending, pageLeft } from './navigation'

const { naiveTheme, themeOverrides } = useTheme()
</script>

<template>
  <n-config-provider :theme="naiveTheme" :theme-overrides="themeOverrides" :locale="zhTW" :date-locale="dateZhTW">
    <n-global-style />
    <n-message-provider>
      <!-- 換頁超過 150 ms 才出現的頂端細線（Almanac：1 條 2px 洋紅線，不轉圈） -->
      <div class="nav-progress" :class="{ on: navPending }" role="progressbar" aria-label="載入頁面中" :aria-hidden="!navPending" />
      <AppLayout>
        <!-- 換頁轉場：舊頁淡出 → 新頁淡入並上移幾 px（out-in；捲動等 after-leave 之後才做，見 navigation.ts）。
             key 用 path：只改 query（篩選）不重建頁面。 -->
        <router-view v-slot="{ Component, route }">
          <transition name="page" mode="out-in" @after-leave="pageLeft">
            <component :is="Component" :key="route.path" />
          </transition>
        </router-view>
      </AppLayout>
    </n-message-provider>
  </n-config-provider>
</template>

<style>
.page-enter-active { transition: opacity 180ms ease-out, transform 180ms ease-out; }
.page-leave-active { transition: opacity 120ms ease-in; }
.page-enter-from { opacity: 0; transform: translateY(4px); }
.page-leave-to { opacity: 0; }

.nav-progress {
  position: fixed; inset: 0 0 auto 0; height: 2px; z-index: 1000; pointer-events: none;
  background: var(--c-accent); transform-origin: 0 50%; transform: scaleX(0); opacity: 0;
}
.nav-progress.on { opacity: 1; animation: nav-progress 2.4s cubic-bezier(.1, .7, .2, 1) forwards; }
@keyframes nav-progress { from { transform: scaleX(0.05); } to { transform: scaleX(0.9); } }

@media (prefers-reduced-motion: reduce) {
  .page-enter-active, .page-leave-active { transition: none; }
  .page-enter-from { transform: none; }
  .nav-progress.on { animation: none; transform: scaleX(1); opacity: 0.6; }
}
</style>
