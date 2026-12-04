import { ref, shallowRef, watch, type WatchSource } from 'vue'

/** 簡單的非同步載入：data / error / loading，sources 改變時重新載入。 */
export function useAsync<T>(fn: () => Promise<T>, sources: WatchSource[] = []) {
  const data = shallowRef<T | null>(null)
  const error = ref<string | null>(null)
  const loading = ref(false)
  let seq = 0
  async function load() {
    const my = ++seq
    loading.value = true
    error.value = null
    try {
      const v = await fn()
      if (my === seq) data.value = v
    } catch (e) {
      if (my === seq) error.value = e instanceof Error ? e.message : String(e)
    } finally {
      if (my === seq) loading.value = false
    }
  }
  watch(sources, load, { immediate: true })
  return { data, error, loading, reload: load }
}
