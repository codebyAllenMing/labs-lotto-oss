// API client：用 Hono RPC 型別（functions/api/[[route]].ts 的 AppType）
import { hc } from 'hono/client'
import type { AppType } from '../functions/api/[[route]]'
import type {
  Draw, DrawList, GameCode, HiddenEntry, Prize, PrivateSimResponse, ReportDetail, ReportMeta, SimResponse, Status, WhoAmI,
} from '../functions/api/types'

const client = hc<AppType>('/')

async function unwrap<T>(p: Promise<Response>): Promise<T> {
  const res = await p
  if (!res.ok) {
    let msg = `HTTP ${res.status}`
    try {
      const body = (await res.json()) as { error?: string }
      if (body.error) msg = body.error
    } catch { /* 非 JSON */ }
    throw new Error(msg)
  }
  return (await res.json()) as T
}

export const api = {
  latest: () => unwrap<Record<GameCode, Draw | null>>(client.api.latest.$get()),
  draws: (q: { game?: GameCode; from?: string; to?: string; limit?: number; offset?: number }) =>
    unwrap<DrawList>(
      client.api.draws.$get({
        query: {
          game: q.game,
          from: q.from,
          to: q.to,
          limit: q.limit !== undefined ? String(q.limit) : undefined,
          offset: q.offset !== undefined ? String(q.offset) : undefined,
        },
      }),
    ),
  draw: (game: GameCode, period: number) =>
    unwrap<Draw>(client.api.draws[':game'][':period'].$get({ param: { game, period: String(period) } })),
  reports: (game?: GameCode) => unwrap<ReportMeta[]>(client.api.reports.$get({ query: { game } })),
  report: (slug: string) => unwrap<ReportDetail>(client.api.reports[':slug'].$get({ param: { slug } })),
  status: () => unwrap<Status>(client.api.status.$get()),
  sim: (game: GameCode) => unwrap<SimResponse>(client.api.sim.$get({ query: { game } })),
}

// ---------- 站主專區：/api/private/*（Cloudflare Access 驗證；契約見 db/d1/API.md） ----------
// 沒登入時 Access 會把請求轉到登入頁（302）：redirect 'manual' 讓它變成 opaqueredirect，不跟著跑去別的網域。
// 一律 cache 'no-store'（伺服器也回 Cache-Control: private, no-store）。

/** 沒登入（或登入的不是站主）：opaqueredirect、401、403。 */
export class NotOwnerError extends Error {
  constructor() {
    super('這一頁只有站主能看。')
    this.name = 'NotOwnerError'
  }
}
export const isNotOwner = (e: unknown) => e instanceof NotOwnerError

async function privateGet<T>(path: string): Promise<T> {
  const res = await fetch(`/api/private${path}`, { redirect: 'manual', cache: 'no-store', credentials: 'same-origin' })
  if (res.type === 'opaqueredirect' || res.status === 401 || res.status === 403) throw new NotOwnerError()
  return unwrap<T>(Promise.resolve(res))
}

export const privateApi = {
  whoami: () => privateGet<WhoAmI>('/whoami'),
  report: (slug: string) => privateGet<ReportDetail>(`/reports/${encodeURIComponent(slug)}`),
  hiddenList: () => privateGet<HiddenEntry[]>('/hidden'),
  /** 隱藏報表：某策略在某彩種最新的一份。 */
  hidden: (strategy: string, game: GameCode) =>
    privateGet<ReportDetail>(`/hidden/${encodeURIComponent(strategy)}?${new URLSearchParams({ game })}`),
  sim: (game: GameCode) => privateGet<PrivateSimResponse>(`/sim?${new URLSearchParams({ game })}`),
}

export type { Draw, DrawList, GameCode, HiddenEntry, Prize, PrivateSimResponse, ReportDetail, ReportMeta, SimResponse, Status, WhoAmI }
export { GAMES } from '../functions/api/types'
