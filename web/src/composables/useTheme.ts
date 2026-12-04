// 深色模式：預設跟隨系統，可手動切換（auto → light → dark）。
// Naive UI themeOverrides、ECharts theme、CSS 變數都由同一份 token（theme/tokens.ts）產生，一起切換。
import { computed, watchEffect } from 'vue'
import { createGlobalState, useColorMode, usePreferredDark } from '@vueuse/core'
import { darkTheme } from 'naive-ui'
import { applyCssVars, dark, light } from '../theme/tokens'
import { naiveOverrides } from '../theme/naive'
import { echartsTheme as buildEchartsTheme } from '../theme/echartsTheme'

export type ThemeMode = 'auto' | 'light' | 'dark'

export const useTheme = createGlobalState(() => {
  // useColorMode 會寫入 localStorage；讀寫失敗（無痕、被封鎖）時 vueuse 會吞掉錯誤並退回預設值
  const mode = useColorMode<ThemeMode>({
    storageKey: 'labs-lotto-color-mode',
    emitAuto: true,
    initialValue: 'auto',
  })
  const systemDark = usePreferredDark()
  const isDark = computed(() => mode.value === 'dark' || (mode.value === 'auto' && systemDark.value))
  const tokens = computed(() => (isDark.value ? dark : light))
  const naiveTheme = computed(() => (isDark.value ? darkTheme : null))
  const themeOverrides = computed(() => naiveOverrides(tokens.value))
  const echartsTheme = computed(() => buildEchartsTheme(tokens.value))
  watchEffect(() => applyCssVars(tokens.value, isDark.value))
  const order: ThemeMode[] = ['auto', 'light', 'dark']
  function cycle() {
    mode.value = order[(order.indexOf(mode.value as ThemeMode) + 1) % order.length]
  }
  const label = computed(() => ({ auto: '跟隨系統', light: '淺色', dark: '深色' })[mode.value as ThemeMode])
  return { mode, isDark, tokens, naiveTheme, themeOverrides, echartsTheme, cycle, label }
})
