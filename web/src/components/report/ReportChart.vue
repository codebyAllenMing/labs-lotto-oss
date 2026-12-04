<script setup lang="ts">
import { computed, ref } from 'vue'
import '../../echarts'  // 按需註冊 ECharts 模組（只有報表頁會載入）
import VChart from 'vue-echarts'
import { useElementSize, useMediaQuery } from '@vueuse/core'
import type { DataChart, Dataset } from '../../../functions/api/types'
import { useTheme } from '../../composables/useTheme'
import { chartAutoHeight, chartOption } from './reportData'

const props = defineProps<{ chart: DataChart; dataset?: Dataset }>()
const { echartsTheme, tokens } = useTheme()
const narrow = useMediaQuery('(max-width: 40rem)')
const box = ref<HTMLElement | null>(null)
const { width } = useElementSize(box)
// 寬度只用來估圖例要幾行、類別標籤放不放得下，所以只分幾級；同一級內改變寬度不會重建 option（重建會重設縮放範圍）。
// 一律取「不超過實際寬度」的那一級：估得比實際寬，圖例會少算一行、蓋到 y 軸名稱
// 手機寬度每 10px 一級（估得太保守，圖例會多空一行）；手機不太會改變寬度，不常重建
const WIDTH_CLASSES = [900, 800, 720, 640, 560, 480, ...Array.from({ length: 26 }, (_, i) => 470 - i * 10)]
const widthClass = computed(() => WIDTH_CLASSES.find((c) => c <= width.value) ?? 220)
const option = computed(() => chartOption(props.chart, props.dataset, tokens.value, { compact: narrow.value, width: widthClass.value }))
// 個別圖表可以指定高度（日曆、配對熱力圖這類方形或很高的圖）；沒指定時，橫條圖依類別數自動加高
const heightStyle = computed(() => {
  const h = (narrow.value ? props.chart.heightCompact : props.chart.height) ?? chartAutoHeight(option.value)
  return h ? { height: `${h}px` } : undefined
})
</script>

<template>
  <div ref="box" class="report-chart" role="img" :aria-label="chart.title" :style="heightStyle">
    <!-- theme 改變時 vue-echarts 會重新建立圖表 -->
    <v-chart v-if="width > 0" class="canvas" :option="option" :theme="echartsTheme" :update-options="{ notMerge: true }" autoresize />
  </div>
</template>

<style scoped>
.report-chart { width: 100%; min-width: 0; height: var(--chart-h, 440px); }
.canvas { width: 100%; height: 100%; }
</style>
