import { createRouter, createWebHistory } from 'vue-router'
import { installNavigation, installOwnerGuard, scrollBehavior } from './navigation'

const ReportPage = () => import('./pages/ReportPage.vue')

export const router = createRouter({
  history: createWebHistory(),
  scrollBehavior,
  routes: [
    { path: '/', name: 'home', component: () => import('./pages/HomePage.vue'), meta: { title: '最新開獎' } },
    { path: '/history', name: 'history', component: () => import('./pages/HistoryPage.vue'), meta: { title: '歷史開獎' } },
    { path: '/reports', name: 'reports', component: () => import('./pages/ReportsPage.vue'), meta: { title: '報表' } },
    { path: '/reports/:slug', name: 'report', component: ReportPage, props: true, meta: { title: '報表' } },
    { path: '/sim', name: 'sim', component: () => import('./pages/SimPage.vue'), meta: { title: '模擬選號' } },
    { path: '/learn', name: 'learn', component: () => import('./pages/LearnPage.vue'), meta: { title: '學習地圖' } },
    { path: '/about', name: 'about', component: () => import('./pages/AboutPage.vue'), meta: { title: '關於' } },
    // ---------- 站主專區（meta.private）：Cloudflare Access 在邊緣擋這些路徑和 /api/private/*；頁面加 robots noindex ----------
    // 進來前先問 whoami（navigation.ts installOwnerGuard）；沒登入 → 整頁重新載入，讓 Access 轉到登入頁。
    { path: '/me', name: 'me', component: () => import('./pages/MePage.vue'), meta: { title: '站主專區', private: true } },
    { path: '/me/sim', name: 'me-sim', component: () => import('./pages/MeSimPage.vue'), meta: { title: '模擬選號（站主）', private: true } },
    { path: '/me/reports/:slug', name: 'me-report', component: () => import('./pages/MeReportPage.vue'), props: true, meta: { title: '報表（站主）', private: true } },
    // 隱藏報表：網站任何地方都不連到這裡；代號對應由 /api/private/hidden 提供
    { path: '/x/:hkey', name: 'hidden', component: () => import('./pages/HiddenReportPage.vue'), props: true, meta: { title: '報表', private: true } },
    { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('./pages/NotFoundPage.vue'), meta: { title: '找不到頁面' } },
  ],
})

// 在首頁或清單閒置時先下載報表頁的程式（含 ECharts），點進報表時就不用等。
installNavigation(router, ReportPage)
installOwnerGuard(router)

// 部署後，還開著的舊分頁會去抓已經不存在的舊版程式檔（檔名含雜湊）→ vite:preloadError。
// 重新載入一次拿新版；sessionStorage 記下時間，10 秒內又發生就不再重載（避免無限循環），交給錯誤畫面。
const RELOAD_KEY = 'labs-lotto:preload-reload'
window.addEventListener('vite:preloadError', (e) => {
  let last = 0
  try { last = Number(sessionStorage.getItem(RELOAD_KEY) ?? 0) } catch { /* 存取被擋 */ }
  if (Date.now() - last < 10_000) return
  try { sessionStorage.setItem(RELOAD_KEY, String(Date.now())) } catch { /* 存取被擋就不重載，避免循環 */ return }
  e.preventDefault()
  window.location.reload()
})

router.afterEach((to) => {
  document.title = to.meta.title ? `${to.meta.title}｜Labs-Lotto` : 'Labs-Lotto'
})
