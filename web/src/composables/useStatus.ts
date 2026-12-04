// 資料更新狀態（頁尾與首頁共用，只抓一次）
import { computed } from 'vue'
import { createGlobalState } from '@vueuse/core'
import { api } from '../api'
import { useAsync } from './useAsync'
import { dateTime } from '../format'

type Sync = { at?: string; periods?: Record<string, number>; sent?: Record<string, number> }
const STALE_MS = 5 * 24 * 3600 * 1000 // 每週開四天獎，超過 5 天沒同步就提醒

export const useStatus = createGlobalState(() => {
  const status = useAsync(() => api.status())
  const sync = computed(() => (status.data.value?.last_sync ?? null) as Sync | null)
  const at = computed(() => (sync.value?.at ? dateTime(sync.value.at) : null))
  const problem = computed<string | null>(() => {
    if (status.error.value) return '讀不到更新狀態'
    if (status.loading.value || !status.data.value) return null
    if (!sync.value?.at) return '還沒有同步紀錄'
    const upd = status.data.value.last_update_status as Record<string, unknown> | null
    if (upd && (upd.ok === false || upd.status === 'error' || upd.status === 'failed' || upd.error)) {
      return '最近一次更新失敗'
    }
    const t = Date.parse(sync.value.at)
    if (Number.isFinite(t) && Date.now() - t > STALE_MS) return '超過 5 天沒有更新'
    return null
  })
  return { status, sync, at, problem }
})
