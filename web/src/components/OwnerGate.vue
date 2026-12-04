<script setup lang="ts">
// 站主專區頁面的外框：是站主 → 顯示內容（slot）；沒登入 → 說明＋登入連結；其他錯誤 → 訊息＋重試。
// 路由守門（navigation.ts installOwnerGuard）已經先問過 whoami，這裡只看結果。
// title：還不能顯示內容時的頁面標題（h1）。
// 「登入」是一般的 <a>（整頁載入），Cloudflare Access 才會在邊緣攔下來轉到登入頁。
import { useRoute } from 'vue-router'
import { useOwner } from '../composables/useOwner'

defineProps<{ title?: string }>()
const owner = useOwner()
const route = useRoute()
</script>

<template>
  <slot v-if="owner.state.value === 'owner'" />
  <div v-else class="gate-page">
  <header v-if="title" class="page-head"><h1>{{ title }}</h1></header>
  <div v-if="owner.state.value === 'unknown'" class="gate quiet" role="status">確認登入狀態…</div>
  <div v-else class="gate" role="alert">
    <h2>{{ owner.state.value === 'anon' ? '這一頁只有站主能看' : '暫時無法確認登入狀態' }}</h2>
    <p v-if="owner.state.value === 'anon'">
      這裡放的是各方法對下一期的輸出、待開獎的測試組合和隱藏報表，需要站主登入。公開的報表、往前驗證成績和已對獎的結果都在其他頁面。
    </p>
    <p v-else class="err">{{ owner.error.value }}</p>
    <p class="go">
      <a v-if="owner.state.value === 'anon'" :href="route.fullPath" class="btn btn--primary">站主登入</a>
      <button v-else type="button" class="btn btn--primary" @click="owner.ensure(true)">重試</button>
      <RouterLink to="/" class="btn">回最新開獎</RouterLink>
    </p>
    <p class="muted small">開獎為隨機，統計不能預測中獎。</p>
  </div>
  </div>
</template>

<style scoped>
.page-head + .gate { border-top: 0; }
.gate { margin-top: var(--space-lg); padding: var(--space-md) 0; border-top: var(--rule-bar) solid var(--c-rule-2); max-width: 44em; }
.gate h2 { font-size: var(--text-lg); margin-bottom: var(--space-xs); }
.gate p { color: var(--c-ink-2); }
.gate .err { overflow-wrap: anywhere; }
.quiet { color: var(--c-muted); min-height: 120px; }
.go { margin: var(--space-md) 0; display: flex; flex-wrap: wrap; gap: var(--space-sm); }
</style>
