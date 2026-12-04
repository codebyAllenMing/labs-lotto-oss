<script setup lang="ts">
// 資料更新狀態：時間 + 圖示與文字（不只靠顏色）
import AppIcon from './AppIcon.vue'
import { useStatus } from '../composables/useStatus'

const { at, problem, status } = useStatus()
</script>

<template>
  <p class="data-status" :class="{ bad: !!problem }">
    <template v-if="status.loading.value && !status.data.value">資料更新：讀取中</template>
    <template v-else>
      資料更新 <span class="num">{{ at ?? '—' }}</span>
      <span class="state"><AppIcon :name="problem ? 'warn' : 'check'" />{{ problem ?? '正常' }}</span>
    </template>
  </p>
</template>

<style scoped>
.data-status { display: inline-flex; flex-wrap: wrap; align-items: center; gap: var(--space-2xs) var(--space-xs); color: var(--c-muted); }
.state { display: inline-flex; align-items: center; gap: 2px; color: var(--c-good); }
.bad .state { color: var(--c-warn); }
</style>
