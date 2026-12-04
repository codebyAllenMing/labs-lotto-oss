<script setup lang="ts">
// 載入中 / 錯誤 / 沒資料 的共用顯示（純文字加一條線，不用卡片、不轉圈）
defineProps<{ loading?: boolean; error?: string | null; empty?: boolean; emptyText?: string }>()
</script>

<template>
  <div v-if="error" class="state error" role="alert">
    <h2>載入失敗</h2>
    <p>{{ error }}</p>
  </div>
  <p v-else-if="loading" class="state quiet" role="status" aria-live="polite">載入中…</p>
  <p v-else-if="empty" class="state quiet">{{ emptyText ?? '沒有資料' }}</p>
  <slot v-else />
</template>

<style scoped>
.state { padding: var(--space-md) 0; border-top: var(--rule-bar) solid var(--c-rule-2); min-width: 0; }
.quiet { min-height: 120px; color: var(--c-muted); }
.error h2 { font-size: var(--text-lg); color: var(--c-bad); margin-bottom: var(--space-2xs); }
.error p { color: var(--c-ink-2); overflow-wrap: anywhere; max-width: 65ch; }
</style>
