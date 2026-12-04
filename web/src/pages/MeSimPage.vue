<script setup lang="ts">
// 站主專區的模擬選號：/me/sim。和公開的 /sim 同一個元件（SimPage），full 模式改抓 /api/private/sim：
// 有待開獎的號碼（每個方法旁邊附同一方法的往前驗證成績，README 紅線）和自己挑的注單。
import OwnerGate from '../components/OwnerGate.vue'
import SimPage from './SimPage.vue'
</script>

<template>
  <div class="me-sim">
    <OwnerGate title="模擬選號">
      <SimPage full />
    </OwnerGate>
  </div>
</template>
