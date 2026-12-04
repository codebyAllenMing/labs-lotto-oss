// 配色 token：全站唯一來源。Naive UI themeOverrides、ECharts theme、CSS 變數（--c-*）都從這裡產生。
// 風格：Almanac（參考 hallmark 的 almanac 主題）——冷灰藍紙、藍黑墨、兩種線寬、直角，一個洋紅強調色。
// 原始值是 oklch（見註解），轉成 hex 是因為 ECharts 不吃 oklch。深色版依「同色相、紙變暗、墨變亮、強調色降彩度提亮」推導。
// 對比（WCAG）：ink/paper ≥ 11.8、muted/paper ≥ 6.1、accent/paper ≥ 5.0（淺）／5.7（深）。
export type Tokens = {
  paper: string      // 頁面底色（冷灰藍紙）
  paper2: string     // 一階：well、交替列、hover
  paper3: string     // 二階：隨機色帶、選取中
  sheet: string      // 「印刷頁」：表格、圖表放在上面
  ink: string        // 標題、主要數字
  ink2: string       // 內文
  muted: string      // 標籤、說明、表頭
  rule: string       // 細線（1px，分列）
  rule2: string      // 粗線（2px，標題下、表頭下）
  accent: string     // 洋紅：主要按鈕、連結底線、圖表中「策略」那條線、最新一期。整個畫面 < 5%
  accent2: string    // 洋紅 hover / pressed
  accentInk: string  // 洋紅底上的字
  accentSoft: string // 洋紅淡底（被選中的列）
  focus: string
  band: string       // 隨機 5%–95% 色帶
  good: string
  warn: string
  bad: string
  chart: string[]    // 圖表系列色（固定順序）：洋紅 → 墨 → 中灰 → 淺灰；第一個留給「論點」那條
}

export const light: Tokens = {
  paper: '#c4cbd2',     // oklch(84% .012 245)
  paper2: '#bbc2c8',    // oklch(81% .012 245)
  paper3: '#aeb5bb',    // oklch(77% .012 245)
  sheet: '#e5eaef',     // oklch(93.5% .008 245)
  ink: '#060e15',       // oklch(16% .020 245)
  ink2: '#182027',      // oklch(24% .018 245)
  muted: '#3b434b',     // oklch(38% .016 245)
  rule: '#a1a9af',      // oklch(73% .013 240)
  rule2: '#2b343b',     // oklch(32% .018 240)
  accent: '#970d63',    // oklch(45% .180 350)
  accent2: '#76004b',   // oklch(37% .160 350)
  accentInk: '#f2f6f9',
  accentSoft: 'rgba(151, 13, 99, 0.10)',
  focus: '#9d0367',
  band: 'rgba(59, 67, 75, 0.16)',
  good: '#0b5d2a',
  warn: '#764c00',
  bad: '#972527',
  chart: ['#970d63', '#182027', '#5d666e', '#8c959c'],
}

export const dark: Tokens = {
  paper: '#0b1014',     // oklch(17% .012 245)
  paper2: '#1e2428',    // oklch(25.5% .012 245)：比 sheet 再亮一階，展開區（well）在 sheet 上才看得出來
  paper3: '#262c31',    // oklch(29% .012 245)
  sheet: '#161a1e',     // oklch(21.5% .010 245)：比紙亮一階（深色模式卡片要比底亮）
  ink: '#e7ecf0',       // oklch(94% .008 245)
  ink2: '#ccd2d7',      // oklch(86% .010 245)
  muted: '#97a0a7',     // oklch(70% .014 245)
  rule: '#2b3136',      // oklch(31% .013 240)
  rule2: '#9ca6ae',     // oklch(72% .016 240)
  accent: '#d4679f',    // oklch(66% .150 350)
  accent2: '#e181b0',   // oklch(72% .130 350)
  accentInk: '#060e15',
  accentSoft: 'rgba(212, 103, 159, 0.14)',
  focus: '#db6ea5',
  band: 'rgba(151, 160, 167, 0.30)',   // 深色底上 0.16 幾乎看不見（2026-11-30 調高）
  good: '#69ba7c',
  warn: '#e4ac59',
  bad: '#e2726b',
  chart: ['#d4679f', '#ccd2d7', '#a1aab1', '#535b62'],   // 中灰、淺灰拉開距離：深色底上兩種灰的長條才分得出來
}

// 中文字：標題（Hanken Grotesk）配 Noto Sans TC；內文用系統黑體（蘋方／Noto Sans TC；2026-11-30 從明體改掉，手機長時間閱讀較不吃力）；數字一律 IBM Plex Mono。
export const FONT_DISPLAY =
  '"Hanken Grotesk", "Noto Sans TC", -apple-system, "PingFang TC", "Microsoft JhengHei", sans-serif'
export const FONT_BODY =
  '-apple-system, BlinkMacSystemFont, "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", "Segoe UI", sans-serif'
export const FONT_MONO =
  '"IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, "Noto Sans TC", monospace'

const kebab = (s: string) => s.replace(/[A-Z0-9]+/g, (m) => `-${m.toLowerCase()}`)

/** 把 token 寫成 :root 上的 CSS 變數（--c-paper、--c-paper-2、--c-accent…）。 */
export function applyCssVars(t: Tokens, isDark: boolean) {
  const el = document.documentElement
  for (const [k, v] of Object.entries(t)) {
    if (typeof v === 'string') el.style.setProperty(`--c-${kebab(k)}`, v)
  }
  el.dataset.theme = isDark ? 'dark' : 'light'
  el.style.colorScheme = isDark ? 'dark' : 'light'
}
