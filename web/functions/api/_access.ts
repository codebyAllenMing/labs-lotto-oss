// 站主專區（/api/private/*）的 Cloudflare Access 驗證。
// - 邊緣：Cloudflare Access 只保護 /me*、/x/*、/api/private/* 這些路徑（設定在 Cloudflare，不在 repo）。
// - 這裡：Functions 自己再驗一次 JWT（RS256 + JWKS），不只相信「有經過 Access」；設定不完整就一律 503（fail closed）。
// 環境變數（Pages 專案的 env／secret，不寫進 wrangler.toml）：ACCESS_TEAM_DOMAIN、ACCESS_AUD、OWNER_EMAIL。
// 本機開發：web/.dev.vars 設 DEV_ACCESS_BYPASS=1，而且請求的 host 是 127.0.0.1 或 localhost 才放行。
import type { MiddlewareHandler } from 'hono'
import { cookieToken, verifyAccessJwt, type JwksFetcher } from './_jwt'

export type AccessBindings = {
  ACCESS_TEAM_DOMAIN?: string
  ACCESS_AUD?: string
  OWNER_EMAIL?: string
  DEV_ACCESS_BYPASS?: string
}

export type AccessVariables = { ownerEmail: string }

const LOCAL_HOSTS = new Set(['127.0.0.1', 'localhost'])

/** 測試時可以換掉 JWKS 的來源；正式環境用 fetch。 */
export function requireOwner(fetcher?: JwksFetcher): MiddlewareHandler<{ Bindings: AccessBindings; Variables: AccessVariables }> {
  return async (c, next) => {
    const env = c.env ?? {}
    const host = new URL(c.req.url).hostname
    if (env.DEV_ACCESS_BYPASS === '1' && LOCAL_HOSTS.has(host)) {
      c.set('ownerEmail', env.OWNER_EMAIL?.trim() || 'dev@localhost')
      return next()
    }
    const teamDomain = env.ACCESS_TEAM_DOMAIN?.trim().replace(/^https:\/\//, '').replace(/\/+$/, '')
    const aud = env.ACCESS_AUD?.trim()
    const owner = env.OWNER_EMAIL?.trim()
    if (!teamDomain || !aud || !owner) return c.json({ error: '站主專區尚未設定' }, 503)

    const token = c.req.header('Cf-Access-Jwt-Assertion')?.trim() || cookieToken(c.req.header('Cookie'))
    if (!token) return c.json({ error: '需要登入' }, 401)
    const r = await verifyAccessJwt(token, { teamDomain, aud, ownerEmail: owner }, { fetcher })
    if (!r.ok) {
      if (r.reason === 'email not allowed') return c.json({ error: '沒有權限' }, 403)
      return c.json({ error: '需要登入' }, 401)
    }
    c.set('ownerEmail', r.email)
    return next()
  }
}
