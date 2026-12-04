// 全站共用的彩種切換（記在 localStorage）
import { createGlobalState, useLocalStorage } from '@vueuse/core'
import { computed } from 'vue'
import { GAMES, type GameCode } from '../api'

export const useGame = createGlobalState(() => {
  const stored = useLocalStorage<string>('labs-lotto-game', GAMES[0])
  const game = computed<GameCode>({
    get: () => ((GAMES as readonly string[]).includes(stored.value) ? (stored.value as GameCode) : GAMES[0]),
    set: (v) => (stored.value = v),
  })
  return { game }
})
