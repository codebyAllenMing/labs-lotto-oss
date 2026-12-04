// ECharts 自訂 theme（深淺各一套），以物件傳給 vue-echarts 的 :theme。
// Almanac 的圖表規則：一條論點系列用洋紅 2px，其餘中性；格線 1px 實線、少；不用陰影、漸層、3D；數字用等寬字。
import { FONT_BODY, FONT_MONO, type Tokens } from './tokens'

export function echartsTheme(t: Tokens): Record<string, unknown> {
  const axis = {
    axisLine: { show: true, lineStyle: { color: t.rule2, width: 1 } },
    axisTick: { show: false },
    axisLabel: { color: t.muted, fontFamily: FONT_MONO, fontSize: 11 },
    nameTextStyle: { color: t.muted, fontFamily: FONT_BODY, fontSize: 12 },
    splitLine: { show: true, lineStyle: { color: t.rule, width: 1, type: 'solid' } },
    splitArea: { show: false },
  }
  return {
    color: t.chart,
    backgroundColor: 'transparent',
    textStyle: { fontFamily: FONT_BODY, color: t.ink2 },
    title: { textStyle: { color: t.ink, fontWeight: 600 }, subtextStyle: { color: t.muted } },
    // 類別軸預設不畫格線；策略打開時（橫向點狀圖分列）用細線色，深色模式才不會是亮白線
    categoryAxis: { ...axis, splitLine: { show: false, lineStyle: { color: t.rule, width: 1, type: 'solid' } } },
    valueAxis: { ...axis, axisLine: { show: false }, splitNumber: 4 },
    logAxis: { ...axis, axisLine: { show: false }, minorSplitLine: { show: false } },
    timeAxis: axis,
    legend: {
      textStyle: { color: t.ink2, fontFamily: FONT_BODY, fontSize: 13 },
      inactiveColor: t.muted,
      itemWidth: 16,
      itemHeight: 3,
      itemGap: 16,
      icon: 'rect',
    },
    tooltip: {
      backgroundColor: t.sheet,
      borderColor: t.rule2,
      borderWidth: 1,
      padding: [8, 10],
      textStyle: { color: t.ink, fontFamily: FONT_BODY, fontSize: 13 },
      axisPointer: {
        lineStyle: { color: t.muted, width: 1 },
        crossStyle: { color: t.muted },
        shadowStyle: { color: t.band },
      },
      extraCssText: 'box-shadow: none; border-radius: 0;',
    },
    line: { lineStyle: { width: 2 }, symbolSize: 6, symbol: 'circle', smooth: false },
    bar: { itemStyle: { borderRadius: 0 }, barGap: '10%', barCategoryGap: '30%', barMaxWidth: 24 },
    dataZoom: {
      backgroundColor: 'transparent',
      borderColor: t.rule,
      fillerColor: t.band,
      handleStyle: { color: t.sheet, borderColor: t.ink2 },
      moveHandleStyle: { color: t.rule },
      dataBackground: { lineStyle: { color: t.muted }, areaStyle: { color: t.band } },
      selectedDataBackground: { lineStyle: { color: t.accent }, areaStyle: { color: t.accentSoft } },
      textStyle: { color: t.muted, fontFamily: FONT_MONO, fontSize: 10 },
      brushStyle: { color: t.band },
      emphasis: { handleStyle: { borderColor: t.accent }, moveHandleStyle: { color: t.muted } },
    },
    visualMap: { textStyle: { color: t.ink2 } },
  }
}
