// 下一期開獎日的推算（純函式，不依賴 Vue）。
// 只看例行開獎日（docs/rules.md 第 2 節）：威力彩週一、四，大樂透週二、五；開獎時間都是 20:30（docs/rules.md 第 1 節）。
// 大樂透春節期間天天開獎的特殊日期沒有同步到 D1，這裡不推算，畫面上另外註明。
// 「現在」一律換算成台北時間；不用資料裡最新一期的日期往後推，因為資料可能落後（例如今晚的開獎還沒抓進來）。
import type { GameCode } from './api'

/** 例行開獎日（0 = 週日）。 */
export const DRAW_WEEKDAYS: Record<GameCode, readonly number[]> = { super638: [1, 4], lotto649: [2, 5] }
/** 開獎時間（台北時間）。 */
export const DRAW_TIME = '20:30'
const DRAW_MINUTES = 20 * 60 + 30

export type NextDraw = {
  /** 下一期開獎日 YYYY-MM-DD（台北時間）。 */
  date: string
  /** 是不是今天。 */
  today: boolean
  /** 今天是開獎日、已過 20:30，但資料裡還沒有今天這期（開獎了，資料還在更新）。 */
  pending: boolean
}

/** 台北時間的日期 YYYY-MM-DD 和當天第幾分鐘。 */
export function taipeiNow(now: Date): { ymd: string; minutes: number } {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Asia/Taipei', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }).formatToParts(now).map((p) => [p.type, p.value]),
  )
  return { ymd: `${parts.year}-${parts.month}-${parts.day}`, minutes: Number(parts.hour) * 60 + Number(parts.minute) }
}

function addDays(ymd: string, n: number): string {
  const d = new Date(`${ymd}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}
const dow = (ymd: string) => new Date(`${ymd}T00:00:00Z`).getUTCDay()

/**
 * 下一期開獎日。
 * - 今天是開獎日：20:30 之前 → 今天；20:30 之後但資料還沒有今天這期 → 今天（pending）；資料已有今天這期 → 往後找。
 * - latestDate 是資料裡最新一期的開獎日；比它早或同一天的日期都不算「下一期」。
 */
export function nextDraw(game: GameCode, now: Date, latestDate?: string | null): NextDraw {
  const { ymd: today, minutes } = taipeiNow(now)
  const days = DRAW_WEEKDAYS[game]
  const latest = latestDate?.slice(0, 10) ?? ''
  for (let i = 0; i < 8; i++) {
    const d = addDays(today, i)
    if (!days.includes(dow(d)) || d <= latest) continue
    if (i === 0) return { date: d, today: true, pending: minutes >= DRAW_MINUTES }
    return { date: d, today: false, pending: false }
  }
  // 只有 latestDate 在未來（時鐘不準）才會到這裡：從 latestDate 隔天開始找
  let d = addDays(latest, 1)
  while (!days.includes(dow(d))) d = addDays(d, 1)
  return { date: d, today: false, pending: false }
}
