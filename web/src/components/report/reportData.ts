// 報表資料流：把 API 的 chart + dataset 轉成 ECharts option / 表格資料 / CSV（純函式，方便替換外觀）
import { isSection, type Chart, type DataChart, type Dataset } from '../../../functions/api/types'
import { FONT_BODY, FONT_MONO, type Tokens } from '../../theme/tokens'

type Obj = Record<string, unknown>
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v)
const asArr = (v: unknown): Obj[] => (Array.isArray(v) ? v.filter(isObj) : isObj(v) ? [v] : [])

/**
 * 顯示順序：總覽表最前、每期明細最後，其餘照報表給的順序。
 * 有段落標題（type 'section'）的報表是作者自己排好順序的，整份照原順序，不搬動。
 */
export function orderCharts(charts: Chart[]): Chart[] {
  if (charts.some(isSection)) return [...charts]
  const rank = (c: Chart) => (c.type === 'table' && c.dataset === 'overview' ? 0 : c.type === 'table' && c.dataset === 'picks' ? 2 : 1)
  return charts.map((c, i) => ({ c, i })).sort((x, y) => rank(x.c) - rank(y.c) || x.i - y.i).map((x) => x.c)
}

const isBand = (s: Obj) => s.stack !== undefined && isObj(s.areaStyle)
/** 超過這麼多點才補手勢縮放；超過 SLIDER_MIN 才加滑桿（點少時滑桿只是佔位置） */
const ZOOM_MIN = 30
const SLIDER_MIN = 100

/** 圖／表下方的說明：只講怎麼讀這張圖（色帶、對數軸、縮放），不下結論。 */
export function chartCaption(chart: DataChart, ds: Dataset | undefined): string {
  const parts: string[] = []
  if (chart.type === 'table') {
    if (ds?.columns.includes('random_p05')) parts.push((ds.columns.includes('random_median') ? '隨機各欄是電腦隨機選號多組模擬的平均、中位數，以及第 5、第 95 百分位。' : '隨機各欄是電腦隨機選號多組模擬的平均，以及第 5、第 95 百分位。'))
    return parts.join('')
  }
  const opt = chart.option ?? {}
  const series = asArr(opt.series)
  if (series.some((s) => isBand(s) && /隨機/.test(String(s.name ?? '')))) {
    // 有「隨機中位數」虛線才提虛線（有些圖只有色帶）
    const dashed = series.some((s) => s.type === 'line' && !isBand(s) && /隨機/.test(String(s.name ?? '')) && s.stack === undefined)
    parts.push(`灰色帶是純隨機時的 5%–95% 範圍${dashed ? '，虛線是中位數' : ''}；洋紅的線或點落在帶內，代表結果和隨機沒有差別。`)
  }
  if (asArr(opt.yAxis).some((ax) => ax.type === 'log')) parts.push('縱軸是對數刻度，數值為 0 的項目不畫長條。')
  // 和 chartOption 的自動縮放條件一致：只有折線／長條會補縮放（熱力圖、散佈圖不會）；滑桿只在超過 SLIDER_MIN 個點時出現
  const zoomable = series.length > 0 && series.every((s) => s.type === 'line' || s.type === 'bar')
  const n = ds?.rows.length ?? 0
  if (opt.dataZoom !== undefined || (zoomable && opt.xAxis !== undefined && n > ZOOM_MIN)) {
    parts.push(n > SLIDER_MIN ? '拖曳圖下方的滑桿或在圖上縮放，可以只看一段範圍。' : '在圖上用兩指或滑鼠滾輪縮放，可以只看一段範圍。')
  }
  return parts.join('')
}

const nf = new Intl.NumberFormat('zh-TW', { maximumFractionDigits: 3 })
const fmt = (v: unknown) => (typeof v === 'number' ? nf.format(v) : v === null || v === undefined ? '—' : String(v))
const esc = (s: unknown) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!)

const tokenColor = (key: string, t: Tokens): string => {
  const m = /^chart(\d)$/.exec(key)
  if (m) return t.chart[+m[1]] ?? t.muted
  const v = t[key as keyof Tokens]
  return typeof v === 'string' ? v : t.muted
}
/** 策略可以在 option 的任何地方用主題色名稱（'token:accent'、'token:ink'、'token:band'、'token:chart2'…），深淺色模式自動切換 */
function resolveTokens(v: unknown, t: Tokens): unknown {
  if (typeof v === 'string') return v.startsWith('token:') ? tokenColor(v.slice(6), t) : v
  if (Array.isArray(v)) return v.map((x) => resolveTokens(x, t))
  if (isObj(v)) for (const k of Object.keys(v)) v[k] = resolveTokens(v[k], t)
  return v
}

/**
 * 依系列名稱決定顏色，讓同一個東西在每張圖都是同一個顏色（Almanac：只有一條論點系列用洋紅，其餘中性）：
 * 策略／實際 → 洋紅 2px 實線；隨機 → muted 虛線、5%–95% 用 band 色帶、長條用中灰；理論 → 墨色；
 * 其他照順序拿剩下的灰（中灰、淺灰）；第二條以後的「其他」折線改虛線，深色模式兩種灰才分得出來。
 */
function styleSeries(series: Obj[], t: Tokens) {
  const rest = t.chart.slice(2)
  let k = 0
  for (const s of series) {
    const name = typeof s.name === 'string' ? s.name : ''
    const item = isObj(s.itemStyle) ? s.itemStyle : (s.itemStyle = {} as Obj)
    const line = isObj(s.lineStyle) ? s.lineStyle : (s.lineStyle = {} as Obj)
    const isLine = s.type === 'line'
    if (item.color !== undefined) continue
    if (/策略|實際/.test(name)) {
      item.color = t.chart[0]
      if (isLine) {
        if (line.width === undefined) line.width = 2
        if (s.z === undefined) s.z = 5
      }
    } else if (/隨機/.test(name)) {
      if (isLine && isBand(s)) {
        // 隨機 5%–95%：色帶（band 本身已含透明度）
        item.color = t.band
        s.areaStyle = { ...(s.areaStyle as Obj), color: t.band, opacity: 1 }
      } else if (isObj(s.markArea)) {
        // 用 markArea 畫的隨機範圍（橫向點狀圖）：和折線圖的色帶同一個顏色，圖例色塊也一樣
        item.color = t.band
        const ma = s.markArea
        ma.itemStyle = { ...(isObj(ma.itemStyle) ? ma.itemStyle : {}), color: t.band, opacity: 1 }
      } else if (isLine) {
        item.color = t.muted
        if (line.type === undefined) line.type = 'dashed'
        if (line.width === undefined) line.width = 1.5
      } else {
        item.color = t.chart[2]
      }
    } else if (/理論/.test(name)) {
      item.color = t.chart[1]
      if (isLine && line.width === undefined) line.width = 1.5
    } else {
      item.color = rest[k % rest.length]
      if (isLine && k > 0 && line.type === undefined) line.type = 'dashed'
      k++
    }
  }
}

// 圖例的圖示：線＝細橫線、虛線＝三段短線、長條／色帶＝色塊（symbolKeepAspect 讓細線不被拉高）
const ICON_LINE = 'path://M0,0h16v2h-16z'
const ICON_DASH = 'path://M0,0h4v2h-4zM6,0h4v2h-4zM12,0h4v2h-4z'
const ICON_BLOCK = 'path://M0,0h14v9h-14z'
/** 粗估一段文字的寬度（px）：全形字算一個字級、其餘算 0.56 個。 */
const textWidth = (s: string, size: number) => [...s].reduce((w, ch) => w + (ch.charCodeAt(0) > 0x2e7f ? size : size * 0.56), 0)

/** 文字寬度（px）：瀏覽器裡用 canvas 量實際字型，量不到（測試環境）才粗估。 */
let measureCtx: CanvasRenderingContext2D | null | undefined
function measure(s: string, size: number, family = FONT_BODY): number {
  if (measureCtx === undefined) {
    try { measureCtx = typeof document === 'undefined' ? null : document.createElement('canvas').getContext('2d') } catch { measureCtx = null }
  }
  if (!measureCtx) return textWidth(s, size)
  measureCtx.font = `${size}px ${family}`
  return measureCtx.measureText(s).width
}

export type ChartEnv = { compact?: boolean; width?: number }

/** 類別軸上的類別（照出現順序、不重複）：軸有給 data 就用 data，否則從系列 encode 的欄位收集。 */
function categoriesOf(ax: Obj, dim: 'x' | 'y', series: Obj[], columns: string[], rows: unknown[][]): string[] {
  if (Array.isArray(ax.data)) return ax.data.map((d) => (isObj(d) ? String(d.value ?? '') : String(d)))
  const col = series.map((s) => (isObj(s.encode) ? s.encode[dim] : undefined)).find((v) => v !== undefined)
  const i = columns.indexOf(String(Array.isArray(col) ? col[0] : col ?? ''))
  return i < 0 ? [] : [...new Set(rows.map((r) => String(r[i] ?? '')))]
}

/** markLine／markArea 的資料點：{ xAxis: 100 } ↔ { yAxis: 100 }（橫躺之後線還在同一個數值上） */
function swapMarkKeys(v: unknown) {
  if (Array.isArray(v)) { v.forEach(swapMarkKeys); return }
  if (!isObj(v)) return
  const { xAxis, yAxis } = v
  delete v.xAxis; delete v.yAxis
  if (yAxis !== undefined) v.xAxis = yAxis
  if (xAxis !== undefined) v.yAxis = xAxis
}

/** 直立長條 → 橫條（手機上類別名稱太長、直立放不下時）：類別改放左邊、由上往下排。 */
function toHorizontal(base: Obj, series: Obj[]) {
  const x = base.xAxis as Obj, y = base.yAxis as Obj
  const label = { ...(isObj(x.axisLabel) ? x.axisLabel : {}) }
  delete label.rotate
  const cat: Obj = { ...x, inverse: true, axisLabel: { ...label, interval: 0 } }
  delete cat.nameLocation; delete cat.nameGap
  const val: Obj = { ...y }
  delete val.nameTextStyle; delete val.nameGap
  base.xAxis = val
  base.yAxis = cat
  for (const s of series) {
    if (isObj(s.encode)) { const { x: ex, y: ey } = s.encode; s.encode = { ...s.encode, x: ey, y: ex } }
    for (const k of ['markLine', 'markArea'] as const) if (isObj(s[k])) swapMarkKeys((s[k] as Obj).data)
    // 參考線變成直的：標籤放在線的上端（類別軸由上往下排，上端是 start），字維持橫寫
    const ml = s.markLine
    if (isObj(ml) && !(isObj(ml.label) && ml.label.show === false)) ml.label = { ...(isObj(ml.label) ? ml.label : {}), position: 'start' }
  }
}

/** 這張圖建議的高度（px；只有橫條等需要隨類別數變高的圖才有）。ReportChart 在策略沒指定高度時使用。 */
const autoHeights = new WeakMap<Obj, number>()
export const chartAutoHeight = (option: Obj): number | undefined => autoHeights.get(option)

export function chartOption(chart: DataChart, ds: Dataset | undefined, t: Tokens, env: ChartEnv = {}): Obj {
  const compact = env.compact ?? false
  const W = env.width ?? (compact ? 260 : 900)
  const base = resolveTokens(structuredClone(chart.option ?? {}), t) as Obj
  const columns = ds?.columns ?? []
  const rows = ds?.rows ?? []
  base.dataset = { source: [columns, ...rows] }
  if (base.backgroundColor === undefined) base.backgroundColor = 'transparent'
  // Almanac：除了狀態變化之外不動。也避免連續 setOption 時平滑曲線停在補間途中、畫出錯的線
  if (base.animation === undefined) base.animation = false

  const series = asArr(base.series)
  // 熱力圖格子裡的文字：手機上格子太窄、字會擠在一起，只留顏色（點格子仍有提示框）
  if (compact) for (const s of series) if (s.type === 'heatmap' && isObj(s.label)) s.label.show = false
  // 箱形圖：淡底＋墨色框線（Almanac：只有論點系列用洋紅）
  for (const s of series) {
    if (s.type !== 'boxplot') continue
    const item = isObj(s.itemStyle) ? s.itemStyle : (s.itemStyle = {} as Obj)
    if (item.color === undefined) item.color = t.paper2
    if (item.borderColor === undefined) item.borderColor = t.ink2
    if (item.borderWidth === undefined) item.borderWidth = 1
  }
  styleSeries(series, t)
  // 日曆：格線、月份與星期的字跟主題；手機上改成直式、每年一欄並排（橫式一年 53 週在手機上格子太小），
  // 而且只畫最近 2 年（4 年並排每格只剩 6px）；完整資料在表格裡
  let cals = asArr(base.calendar)
  for (const c of cals) {
    c.itemStyle = { color: 'transparent', borderColor: t.rule, borderWidth: 1, ...(isObj(c.itemStyle) ? c.itemStyle : {}) }
    c.splitLine = { lineStyle: { color: t.rule2, width: 1 }, ...(isObj(c.splitLine) ? c.splitLine : {}) }
    c.dayLabel = { color: t.muted, fontSize: 10, nameMap: ['日', '一', '二', '三', '四', '五', '六'], ...(isObj(c.dayLabel) ? c.dayLabel : {}) }
    c.monthLabel = { color: t.muted, fontSize: 10, nameMap: 'ZH', ...(isObj(c.monthLabel) ? c.monthLabel : {}) }
    c.yearLabel = { color: t.ink2, fontSize: 12, fontFamily: FONT_MONO, ...(isObj(c.yearLabel) ? c.yearLabel : {}) }
  }
  if (compact && cals.length) {
    const KEEP = 2
    const drop = Math.max(0, cals.length - KEEP)
    if (drop) {
      cals = cals.slice(drop)
      base.calendar = cals
      base.series = series.filter((s) => s.coordinateSystem !== 'calendar' || Number(s.calendarIndex ?? 0) >= drop)
      for (const s of asArr(base.series)) if (s.coordinateSystem === 'calendar') s.calendarIndex = Number(s.calendarIndex ?? 0) - drop
      // 用 title 元件寫一行小註（graphic 元件沒有註冊）
      if (base.title === undefined) base.title = { text: `手機上只畫最近 ${KEEP} 年，完整資料在下方表格`, left: 0, top: 2, textStyle: { color: t.muted, fontSize: 11, fontWeight: 400, fontFamily: FONT_BODY } }
    }
    const col = (W - 8) / cals.length
    cals.forEach((c, i) => Object.assign(c, {
      orient: 'vertical', left: 8 + i * col + 22, width: col - 28, top: 64, bottom: 56, cellSize: undefined,
      dayLabel: { ...(c.dayLabel as Obj), show: true, firstDay: 0, fontSize: 9 },
      monthLabel: { ...(c.monthLabel as Obj), show: i === 0, fontSize: 9 },
      yearLabel: { ...(c.yearLabel as Obj), position: 'top', margin: 22, fontSize: 11 },
    }))
  }

  const cartesian = base.xAxis !== undefined
  const xs = asArr(base.xAxis), ys = asArr(base.yAxis)
  const single = cartesian && !Array.isArray(base.xAxis) && !Array.isArray(base.yAxis) && xs.length === 1 && ys.length === 1
  // 只用來畫 markLine／markArea 的空系列（data: []）不算在圖的種類裡
  const drawn = series.filter((s) => !(Array.isArray(s.data) && s.data.length === 0))
  // 手機：類別不多、名稱又長（直立放不下）的長條圖改成橫條；點狀標記（scatter）跟著一起轉
  let horizontal = single && ys[0].type === 'category'
  if (compact && single && xs[0].type === 'category' && ys[0].type !== 'category'
      && drawn.some((s) => s.type === 'bar') && drawn.every((s) => s.type === 'bar' || s.type === 'scatter')) {
    const cats = categoriesOf(xs[0], 'x', series, columns, rows)
    const widest = cats.reduce((m, c) => Math.max(m, measure(c, 10, FONT_MONO)), 0)
    const slot = (W - 56) / Math.max(1, cats.length)
    if (cats.length >= 2 && cats.length <= 12 && widest + 4 > slot) {
      toHorizontal(base, series)
      horizontal = true
    }
  }
  // 橫條：高度隨類別數變（每個類別至少 28px，並排的長條多就再高一點）
  if (horizontal && drawn.every((s) => s.type === 'bar' || s.type === 'scatter')) {
    const ay = asArr(base.yAxis)[0]
    const cats = categoriesOf(ay, 'y', series, columns, rows)
    // 手機：類別名稱最多佔圖寬的 4 成，太長就換行（不然繪圖區被擠到剩一半）
    const label = isObj(ay.axisLabel) ? ay.axisLabel : (ay.axisLabel = {} as Obj)
    const maxW = Math.round(W * 0.4)
    if (compact && label.width === undefined && cats.some((c) => measure(c, 11, FONT_MONO) > maxW)) {
      Object.assign(label, { width: maxW, overflow: 'break', lineHeight: 14 })
    }
    const stacks = new Set(series.filter((s) => s.type === 'bar').map((s, i) => (s.stack === undefined ? `#${i}` : String(s.stack))))
    const bars = drawn.filter((s) => s.type === 'bar')
    const barW = bars.reduce((m, s) => Math.max(m, typeof s.barWidth === 'number' ? s.barWidth : typeof s.barMaxWidth === 'number' ? s.barMaxWidth : 9), 0)
    const overlap = bars.some((s) => s.barGap === '-100%')   // 疊在同一個位置的帶子只佔一條
    const per = Math.max(compact ? 26 : 30, (overlap ? 1 : stacks.size) * barW + 16)
    const h = cats.length * per + 120
    if (h > (compact ? 290 : 440)) autoHeights.set(base, h)
  }

  // 資料點多、又沒有設定縮放的圖，補上手勢縮放（自動縮放只給折線／長條：熱力圖、散佈圖的「列數」不是橫軸上的點數）
  const zoomable = series.every((s) => s.type === 'line' || s.type === 'bar')
  if (cartesian && !horizontal && zoomable && base.dataZoom === undefined && rows.length > ZOOM_MIN) base.dataZoom = [{ type: 'inside' }]
  // 滑桿：只有橫軸超過 SLIDER_MIN 個點才放（點少時滑桿只是佔位置）；手勢縮放不擋頁面的上下捲動
  if (cartesian && base.dataZoom !== undefined) {
    let zs = asArr(base.dataZoom)
    const hasSlider = zs.some((z) => z.type === 'slider')
    if (rows.length > SLIDER_MIN && !hasSlider) zs = [...zs, { type: 'slider' }]
    if (rows.length <= SLIDER_MIN && hasSlider) zs = zs.filter((z) => z.type !== 'slider')
    base.dataZoom = zs
  }
  // 熱力圖的色階：沒指定顏色就用主題（少 → 墨色系、中間 → 紙、多 → 洋紅），深淺色自動切換
  const vms = asArr(base.visualMap)
  for (const vm of vms) {
    const inRange = isObj(vm.inRange) ? vm.inRange : (vm.inRange = {} as Obj)
    // scheme: 'sequential'（單向：少 → 多，例如銷售額）；預設雙向（比期望少 → 剛好 → 比期望多）
    if (inRange.color === undefined) inRange.color = vm.scheme === 'sequential' ? [t.paper3, t.accent] : [t.rule2, t.sheet, t.accent]
    delete vm.scheme
    if (vm.textStyle === undefined) vm.textStyle = { color: t.muted, fontSize: 12 }
    if (vm.itemHeight === undefined && vm.orient === 'horizontal') Object.assign(vm, { itemWidth: 12, itemHeight: compact ? 160 : 240 })
  }
  const zooms = asArr(base.dataZoom)
  if (compact) for (const z of zooms) if (z.type === 'inside' && z.preventDefaultMouseMove === undefined) z.preventDefaultMouseMove = false
  const slider = zooms.find((z) => z.type === 'slider')
  const sliderH = compact ? 28 : 22
  if (slider) Object.assign(slider, { height: sliderH, bottom: 6, left: 8, right: compact ? 12 : 20, showDetail: !compact, brushSelect: false, ...slider })

  // 圖例：放在圖的上方靠左、放不下就換行；依行數把繪圖區往下推，圖例不會蓋到 y 軸名稱或線。
  // ECharts 的圖例換行時，行與行之間也用 itemGap，所以每一行的高度是「字高 + itemGap」
  let legendH = 0
  if (isObj(base.legend)) {
    const byName = new Map(asArr(base.series).map((s) => [String(s.name ?? ''), s]))
    const given = Array.isArray(base.legend.data) ? base.legend.data : null
    const names: string[] = given
      ? given.map((d) => (isObj(d) ? String(d.name ?? '') : String(d)))
      : asArr(base.series).filter((s) => s.name !== undefined && !(isObj(s.tooltip) && s.tooltip.show === false)).map((s) => String(s.name))
    const itemGap = compact ? 14 : 18
    const data = names.map((name) => {
      const s = byName.get(name)
      const dashed = s?.type === 'line' && isObj(s.lineStyle) && s.lineStyle.type === 'dashed'
      const icon = !s || s.type !== 'line' || isBand(s) ? ICON_BLOCK : dashed ? ICON_DASH : ICON_LINE
      return { name, icon }
    })
    const given_ = base.legend as Obj
    const style = isObj(given_.textStyle) ? given_.textStyle : {}
    const fs = typeof style.fontSize === 'number' ? style.fontSize : compact ? 12 : 13
    // 寧可估多一行：估少了，最後一行圖例會蓋到 y 軸名稱或線
    const avail = Math.max(120, W - 8)
    let x = 0
    let legendRows = names.length ? 1 : 0
    for (const n of names) {
      const w = 16 + 5 + measure(n, fs) * 1.04 + 2
      if (x > 0 && x + w > avail) { legendRows++; x = 0 }
      x += w + itemGap
    }
    // 不用分頁圖例（手機上要一直點箭頭）：一律換行全部列出
    if (legendRows) legendH = legendRows * (fs + 2) + (legendRows - 1) * itemGap
    base.legend = {
      top: 0, left: 0, itemWidth: 16, itemHeight: 9, itemGap, symbolKeepAspect: true, selectedMode: true,
      ...given_, type: 'plain', textStyle: { ...style, fontSize: fs }, data,
    }
  }
  const autoGrid = base.grid === undefined && cartesian
  if (autoGrid) {
    const xNamed = asArr(base.xAxis).some((ax) => ax.name !== undefined && ax.nameLocation === undefined)
    const yNamed = asArr(base.yAxis).some((ax) => ax.name !== undefined)
    base.grid = {
      left: 8, right: compact ? 12 : 20,
      top: (legendH ? legendH + 12 : 0) + (yNamed ? 30 : 10),
      bottom: (slider ? sliderH + 22 : 8) + (xNamed ? 22 : 0) + (vms.some((v) => v.bottom !== undefined) ? 40 : 0),
      outerBoundsMode: 'same', outerBoundsContain: 'axisLabel',
    }
  }
  // 範圍帶是「下緣 + 帶寬」疊出來的；下緣常是負數，要關掉 ECharts 預設的「同號才疊」
  for (const s of asArr(base.series)) if (s.stack !== undefined && s.stackStrategy === undefined) s.stackStrategy = 'all'
  // 對數軸的長條預設從 1 往下畫（小於 1 的值會倒掛），改成從最小的正值那一格往上畫（直立、橫條都一樣）
  for (const [axes, dim] of [[asArr(base.yAxis), 'y'], [asArr(base.xAxis), 'x']] as const) {
    for (const ax of axes) {
      if (ax.type !== 'log' || ax.min !== undefined || ax.startValue !== undefined) continue
      let min = Infinity
      for (const s of asArr(base.series)) {
        const enc = isObj(s.encode) ? s.encode[dim] : undefined
        const yi = columns.indexOf(String(Array.isArray(enc) ? enc[0] : enc ?? ''))
        if (yi < 0) continue
        for (const r of rows) {
          const v = r[yi]
          if (typeof v === 'number' && v > 0 && v < min) min = v
        }
      }
      if (Number.isFinite(min)) {
        const floor = Math.pow(10, Math.floor(Math.log10(min)))
        Object.assign(ax, { min: floor, startValue: floor })
      }
    }
  }
  for (const ax of asArr(base.yAxis)) {
    // 由上往下排的類別軸（inverse）：軸名稱放在上方（預設 end 會跑到底部、壓到橫軸刻度）
    if (ax.type === 'category' && ax.inverse === true && ax.name !== undefined && ax.nameLocation === undefined) ax.nameLocation = 'start'
    if (ax.nameTextStyle === undefined) ax.nameTextStyle = { align: 'left' }
    if (ax.nameGap === undefined) ax.nameGap = 14
  }
  const heat = series.some((s) => s.type === 'heatmap')
  for (const ax of asArr(base.xAxis)) {
    if (ax.name !== undefined && ax.nameLocation === undefined) Object.assign(ax, { nameLocation: 'middle', nameGap: 28 })
    // 數值軸（手機）：刻度少一點、重疊的刻度字自動藏起來
    if (ax.type !== 'category' && compact) {
      if (ax.splitNumber === undefined) ax.splitNumber = 3
      // 策略指定了 min／max（不是整數刻度）時，頭尾會多出 0.904、0.989 這種刻度字，手機上擠在一起：不顯示
      const fixed = ax.type !== 'log' && (typeof ax.min === 'number' || typeof ax.max === 'number')
      ax.axisLabel = { hideOverlap: true, ...(fixed ? { showMinLabel: false, showMaxLabel: false } : {}), ...(isObj(ax.axisLabel) ? ax.axisLabel : {}) }
    }
    if (ax.type === 'category' && ax.axisLabel === undefined) {
      const size = compact ? 10 : 11
      const cats = categoriesOf(ax, 'x', asArr(base.series), columns, rows)
      const widest = cats.reduce((m, c) => Math.max(m, measure(c, size, FONT_MONO)), 0)
      const slot = (W - 56) / Math.max(1, cats.length)
      if (cats.length && cats.length <= 10) {
        // 類別少（獎項、彩池分組、中幾個）：每個都標；放不下就在類別寬度內換行
        if (widest + 3 <= slot) ax.axisLabel = { interval: 0, fontSize: size }
        else {
          const lineW = Math.max(24, Math.floor(slot - 4))
          ax.axisLabel = { interval: 0, fontSize: size, width: lineW, overflow: 'break', lineHeight: size + 3 }
          // 換行後標籤多一行：軸名稱和繪圖區底部都往下讓一行
          const extra = (Math.min(3, Math.ceil(widest / lineW)) - 1) * (size + 3)
          if (ax.nameLocation === 'middle' && typeof ax.nameGap === 'number') ax.nameGap += extra
          if (autoGrid && isObj(base.grid) && typeof base.grid.bottom === 'number') base.grid.bottom += extra
        }
      } else if (widest + 3 <= slot) {
        ax.axisLabel = { interval: 0, fontSize: size }
      } else if (heat || base.dataZoom === undefined) {
        // 不能縮放的圖（熱力圖等）：固定每隔幾個標一個，間距平均（hideOverlap 會在頭尾留下不規則的空隙）
        ax.axisLabel = { interval: Math.ceil((widest + 8) / Math.max(1, slot)) - 1, fontSize: size }
      } else {
        // 可以縮放的長序列：自動省略，頭尾標籤往內靠才不會被切掉
        ax.axisLabel = { hideOverlap: true, showMinLabel: true, showMaxLabel: true, alignMinLabel: 'left', alignMaxLabel: 'right' }
      }
    }
  }

  // tooltip：自己排版（數字等寬、千分位）；疊出來的範圍帶顯示「下緣 ～ 上緣」而不是帶寬
  if (isObj(base.tooltip) && base.tooltip.formatter === undefined && base.tooltip.trigger === 'axis') {
    const dateIdx = columns.indexOf('draw_date')
    // 數值在哪一軸：類別放在 y 軸（橫條、橫向點狀圖）時，數值在 x
    const vDim = asArr(base.yAxis)[0]?.type === 'category' ? 'x' : 'y'
    const series = asArr(base.series)
    base.tooltip.confine = true
    base.tooltip.formatter = (params: unknown) => {
      const ps = asArr(params)
      if (!ps.length) return ''
      const row0 = ps[0].value as unknown[]
      const head = `${esc(ps[0].axisValueLabel ?? ps[0].name ?? '')}${dateIdx >= 0 && Array.isArray(row0) ? `<span style="color:${t.muted};margin-left:8px">${esc(row0[dateIdx])}</span>` : ''}`
      const lines: string[] = []
      for (const p of ps) {
        const s = series[p.seriesIndex as number]
        if (!s || (isObj(s.tooltip) && s.tooltip.show === false)) continue
        const row = p.value as unknown[]
        const enc = isObj(p.encode) ? p.encode[vDim] : undefined
        const yi = (Array.isArray(enc) ? enc[0] : -1) as number
        let val = fmt(Array.isArray(row) ? row[yi] : p.value)
        // 範圍帶（折線色帶或疊起來的長條）：同一個 stack 裡隱藏的那個系列是下緣
        const baseSeries = s.stack === undefined ? undefined : series.find((o) => o !== s && o.stack === s.stack && isObj(o.tooltip) && o.tooltip.show === false)
        if (baseSeries && Array.isArray(row)) {
          const by = isObj(baseSeries.encode) ? columns.indexOf(String(baseSeries.encode[vDim])) : -1
          const lo = row[by], w = row[yi]
          if (typeof lo === 'number' && typeof w === 'number') val = `${fmt(lo)} ～ ${fmt(lo + w)}`
        }
        lines.push(
          `<div style="display:flex;align-items:center;justify-content:space-between;gap:16px"><span><span style="display:inline-block;width:12px;height:3px;margin-right:8px;vertical-align:middle;background:${esc(typeof p.color === 'string' ? p.color : t.muted)}"></span>${esc(p.seriesName ?? '')}</span><span style="font-family:${esc(FONT_MONO)};font-variant-numeric:tabular-nums">${esc(val)}</span></div>`,
        )
      }
      return `<div style="font-family:${esc(FONT_MONO)};font-weight:500;margin-bottom:4px">${head}</div>${lines.join('')}`
    }
  }
  return base
}

export function tableRows(ds: Dataset | undefined): Record<string, unknown>[] {
  if (!ds) return []
  return ds.rows.map((r, i) => {
    const o: Record<string, unknown> = { __key: i }
    ds.columns.forEach((c, j) => (o[c] = r[j]))
    return o
  })
}

/** 欄名的中文顯示（只影響表頭；CSV 保留原始欄名）。沒列到的照原樣顯示。 */
export const COLUMN_LABELS: Record<string, string> = {
  metric: '指標', strategy: '策略', random_mean: '隨機平均', random_median: '隨機中位數',
  random_p05: '隨機 5%', random_p95: '隨機 95%', period: '期別', draw_date: '開獎日',
  pick: '選號', pick_extra: '選號（第二區／特別號）', actual: '開出', actual_extra: '開出（第二區／特別號）',
  main_hits: '中幾個', extra_hit: '第二區／特別號中', tier: '獎項', name: '獎項名稱', payout: '獎金', cum_pnl: '累積損益',
  theoretical: '理論期望', theoretical_prob: '理論機率', theoretical_count: '理論期望次數',
  sum: '和值', observed: '實際', expected: '隨機理論',
}

export function toCsv(ds: Dataset): string {
  const cell = (v: unknown) => {
    if (v === null || v === undefined) return ''
    const s = typeof v === 'object' ? JSON.stringify(v) : String(v)
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  return [ds.columns, ...ds.rows].map((r) => r.map(cell).join(',')).join('\r\n') + '\r\n'
}

export function downloadCsv(filename: string, ds: Dataset) {
  // 加 BOM，Excel 才會用 UTF-8 開
  const url = URL.createObjectURL(new Blob(['﻿', toCsv(ds)], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
