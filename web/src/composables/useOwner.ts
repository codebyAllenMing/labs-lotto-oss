// 站主身分：問一次 /api/private/whoami，結果留在模組裡（整個分頁共用，換頁不再問）。
// 只有站主專區（/me、/me/*、/x/*）的路由守門會呼叫；公開頁面不碰 /api/private。
// 狀態：
// - 'owner'：Access 驗證過、是站主
// - 'anon'：沒登入或不是站主（opaqueredirect／401／403）
// - 'error'：其他錯誤（例如 503：伺服器沒設定 Access，或網路斷線）——不能當成沒登入去重新導向，否則可能一直轉圈
import { ref } from 'vue'
import { isNotOwner, privateApi } from '../api'

export type OwnerState = 'unknown' | 'owner' | 'anon' | 'error'

const state = ref<OwnerState>('unknown')
const email = ref<string | null>(null)
const error = ref<string | null>(null)
let pending: Promise<OwnerState> | null = null

async function check(): Promise<OwnerState> {
  try {
    const me = await privateApi.whoami()
    email.value = me.email
    error.value = null
    state.value = 'owner'
  } catch (e) {
    email.value = null
    if (isNotOwner(e)) {
      error.value = null
      state.value = 'anon'
    } else {
      error.value = e instanceof Error ? e.message : String(e)
      state.value = 'error'
    }
  }
  return state.value
}

/** 問一次 whoami（同時呼叫只會送出一個請求）；force 重問（例如錯誤後重試）。 */
export function ensureOwner(force = false): Promise<OwnerState> {
  if (force || !pending || state.value === 'error') pending = check()
  return pending
}

export function useOwner() {
  return { state, email, error, ensure: ensureOwner }
}
