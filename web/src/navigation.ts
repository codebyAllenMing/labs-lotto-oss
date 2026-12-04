// 換頁時的捲動、轉場、載入提示，以及「回報表清單」要回到哪裡。
//
// 捲動（router 的 scrollBehavior）：
// - 換到新頁 → 回到頂端；只改 query（例如清單的篩選寫進網址）→ 不動。
// - 瀏覽器上一頁／下一頁 → 回到原本位置。頁面資料是非同步載入的，所以等內容長出來（頁面夠高、主內容沒有「載入中」）再捲，最多等 3 秒。
// - #hash → 捲到那個元素，扣掉頂端固定的頁首高度。
// - 一律等舊頁淡出（out-in 轉場的 after-leave）之後才捲，不然會看到舊頁跳到頂端。
import { ref } from 'vue'
import type { Router, RouterScrollBehavior } from 'vue-router'
import { ensureOwner, useOwner } from './composables/useOwner'

const frame = () => new Promise((r) => requestAnimationFrame(() => r(null)))

// ---------- 轉場閘門：App.vue 的 <Transition @after-leave> 呼叫 pageLeft() ----------
let leaveDone: Promise<void> = Promise.resolve()
let resolveLeave: (() => void) | null = null
function armLeave() {
  resolveLeave?.()
  leaveDone = new Promise<void>((r) => {
    resolveLeave = r
    setTimeout(r, 600) // 保險：轉場事件沒來也不要卡住
  })
}
export function pageLeft() {
  resolveLeave?.()
  resolveLeave = null
}

// ---------- 載入提示：換頁超過 150 ms（多半是在下載該頁的程式）才顯示頂端細線 ----------
export const navPending = ref(false)
let pendingTimer: ReturnType<typeof setTimeout> | undefined
function startPending() {
  clearTimeout(pendingTimer)
  pendingTimer = setTimeout(() => (navPending.value = true), 150)
}
function stopPending() {
  clearTimeout(pendingTimer)
  navPending.value = false
}

// ---------- 從報表清單進來時，記住清單的完整網址（含篩選 query） ----------
export const lastReportsPath = ref('/reports')

function headerOffset() {
  const h = document.querySelector<HTMLElement>('.app-header')
  return (h && getComputedStyle(h).position === 'sticky' ? h.offsetHeight : 0) + 12
}

/** 主內容還在載入：StateView 的「載入中…」或 aria-busy。 */
function mainBusy() {
  return !!document.querySelector('main [role="status"], main [aria-busy="true"]')
}

/** 等到頁面夠高可以捲到 top（且主內容載完），或逾時。 */
async function waitForHeight(top: number, timeout = 3000) {
  const t0 = performance.now()
  for (;;) {
    const max = document.documentElement.scrollHeight - window.innerHeight
    if (max >= top && !mainBusy()) return
    if (performance.now() - t0 > timeout) return
    await frame()
  }
}

async function waitForEl(selector: string, timeout = 3000): Promise<Element | null> {
  const t0 = performance.now()
  for (;;) {
    let el: Element | null = null
    try { el = document.querySelector(selector) } catch { return null }
    if (el && !mainBusy()) return el
    if (performance.now() - t0 > timeout) return el
    await frame()
  }
}

export const scrollBehavior: RouterScrollBehavior = async (to, from, saved) => {
  const samePage = to.path === from.path
  if (!samePage) await leaveDone
  if (saved) {
    await waitForHeight(saved.top)
    return { left: saved.left, top: saved.top }
  }
  if (to.hash) {
    const el = await waitForEl(decodeURIComponent(to.hash).replace(/^#(.+)$/, (_, id: string) => `#${CSS.escape(id)}`))
    if (el) return { el, top: headerOffset() }
  }
  if (samePage) return false // 只改 query（篩選）：留在原位
  return { top: 0, left: 0 }
}

/** 使用者開了省流量，或網路是 2G：不預先下載報表頁（含 ECharts）。 */
function saveData(): boolean {
  const c = (navigator as { connection?: { saveData?: boolean; effectiveType?: string } }).connection
  return !!c && (c.saveData === true || c.effectiveType === '2g' || c.effectiveType === 'slow-2g')
}

/** 跟 router 接起來：轉場閘門、載入提示、記住清單網址、預先下載報表頁程式。 */
export function installNavigation(router: Router, prefetch: () => unknown) {
  let prefetched = false
  router.beforeEach((to, from) => {
    if (to.path !== from.path) startPending()
  })
  router.afterEach((to, from, failure) => {
    stopPending()
    if (failure) return
    // 首次載入（from 沒有 matched）沒有轉場；同一頁只改 query/hash 也沒有
    if (from.matched.length && to.path !== from.path) armLeave()
    if (to.name === 'reports') lastReportsPath.value = to.fullPath
    if (!prefetched && !saveData() && (to.name === 'home' || to.name === 'reports')) {
      prefetched = true
      const idle = (window as { requestIdleCallback?: (cb: () => void) => void }).requestIdleCallback
      idle ? idle(() => void prefetch()) : setTimeout(() => void prefetch(), 1500)
    }
  })
  router.onError(stopPending)
}

/** 上一筆歷史紀錄是不是報表清單（vue-router 把前一個網址放在 history.state.back）。 */
export function backIsReports(router: Router): boolean {
  const back = router.options.history.state.back
  if (typeof back !== 'string') return false
  return router.resolve(back).name === 'reports'
}

/** 回報表清單：上一頁就是清單 → router.back()（篩選與捲動位置都在）；否則 push 最後一次看過的清單網址。 */
export function goBackToReports(router: Router) {
  if (backIsReports(router)) router.back()
  else router.push(lastReportsPath.value)
}


// ---------- 站主專區（meta.private）的守門 ----------
// Cloudflare Access 只在邊緣攔「整頁載入」的請求；從公開頁用 router 點進 /me 不會經過它。
// 所以進私人路由前先問 whoami：
// - 是站主 → 照常進去。
// - 沒登入 → location.assign(完整網址) 整頁重新載入，讓 Access 轉到登入頁，登入後回到同一個網址。
//   防循環：sessionStorage 記下「哪個網址、什麼時候」重新載入過；30 秒內同一個網址又沒登入，就不再重載，
//   直接進頁面顯示「只有站主能看」（例如本機沒開 DEV_ACCESS_BYPASS，或 Access 沒保護這個路徑）。sessionStorage 被擋也不重載。
// - 其他錯誤（503 沒設定、網路斷線）→ 不重載，頁面自己顯示錯誤。
// 公開頁面不經過這裡，也不會呼叫 /api/private。
const LOGIN_KEY = 'labs-lotto:access-login'
const LOGIN_WINDOW_MS = 30_000

function triedLoginRecently(path: string): boolean {
  try {
    const v = JSON.parse(sessionStorage.getItem(LOGIN_KEY) ?? 'null') as { path?: string; t?: number } | null
    return !!v && v.path === path && Date.now() - (v.t ?? 0) < LOGIN_WINDOW_MS
  } catch {
    return true // 讀不到就當作試過了，不冒循環的風險
  }
}
function markLoginTry(path: string): boolean {
  try {
    sessionStorage.setItem(LOGIN_KEY, JSON.stringify({ path, t: Date.now() }))
    return true
  } catch {
    return false
  }
}

let robots: HTMLMetaElement | null = null
function setNoindex(on: boolean) {
  if (on && !robots) {
    robots = document.createElement('meta')
    robots.name = 'robots'
    robots.content = 'noindex,nofollow'
    document.head.appendChild(robots)
  } else if (!on && robots) {
    robots.remove()
    robots = null
  }
}

export function installOwnerGuard(router: Router) {
  router.beforeEach(async (to) => {
    if (!to.meta.private) return
    const s = await ensureOwner()
    if (s !== 'anon') return
    if (triedLoginRecently(to.fullPath) || !markLoginTry(to.fullPath)) return
    window.location.assign(to.fullPath)
    return false
  })
  router.afterEach((to, _from, failure) => {
    if (failure) return
    setNoindex(!!to.meta.private)
    if (to.meta.private && useOwner().state.value === 'owner') {
      // 登入成功進到頁面：清掉防循環紀錄，下次過期還能再轉一次登入頁
      try { if (sessionStorage.getItem(LOGIN_KEY)) sessionStorage.removeItem(LOGIN_KEY) } catch { /* 存取被擋 */ }
    }
  })
}
