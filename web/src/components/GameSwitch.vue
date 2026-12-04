<script setup lang="ts">
// 彩種切換（全站共用狀態）
import { GAMES } from '../api'
import { GAME_NAMES } from '../format'
import { useGame } from '../composables/useGame'

const { game } = useGame()
</script>

<template>
  <div class="seg" role="radiogroup" aria-label="彩種">
    <button v-for="g in GAMES" :key="g" type="button" role="radio" :aria-checked="game === g" @click="game = g">
      {{ GAME_NAMES[g] }}
    </button>
  </div>
</template>
