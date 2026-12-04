<script setup lang="ts">
// 找不到頁面：未知網址、找不到的報表（ReportPage 傳 heading / lead）、未知的隱藏報表代號。
import { RouterLink } from 'vue-router'

withDefaults(defineProps<{ heading?: string; lead?: string }>(), {
  heading: '找不到頁面',
  lead: '這個網址沒有對應的頁面，可能是報表代號打錯，或報表已經下架。',
})
</script>

<template>
  <div class="notfound">
    <header class="page-head">
      <h1>{{ heading }}</h1>
      <p><span class="num">404</span></p>
    </header>
    <p class="lead">{{ lead }}</p>
    <p class="go">
      <RouterLink to="/reports" class="btn btn--primary">看報表清單</RouterLink>
      <RouterLink to="/" class="btn">回最新開獎</RouterLink>
    </p>
  </div>
</template>

<style scoped>
.lead { margin-top: var(--space-lg); max-width: 40em; }
.go { margin-top: var(--space-lg); display: flex; flex-wrap: wrap; gap: var(--space-sm); }
</style>
