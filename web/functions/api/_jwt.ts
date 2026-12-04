// Cloudflare Access JWT 驗證（純 WebCrypto，不依賴任何套件；node --test 可以直接載入，見 web/tests/access.test.mjs）。
// 這個檔案不能 import 其他模組，node 的型別剝除才載得進來。

export type Jwk = { kid?: string; kty?: string; alg?: string; n?: string; e?: string; use?: string; [k: string]: unknown }
export type Jwks = { keys: Jwk[] }
export type JwksFetcher = (url: string) => Promise<Jwks>

export type AccessConfig = {
  /** 例如 myteam.cloudflareaccess.com（不含 https://） */
  teamDomain: string
  /** Access 應用程式的 Application Audience (AUD) tag */
  aud: string
  /** 唯一允許的 email（不分大小寫） */
  ownerEmail: string
}

export type VerifyResult = { ok: true; email: string } | { ok: false; reason: string }

/** exp／nbf／iat 容許的時鐘誤差（秒） */
export const CLOCK_SKEW_SEC = 60
/** JWKS 在記憶體裡快取多久（毫秒） */
export const JWKS_TTL_MS = 10 * 60 * 1000

function b64urlToBytes(s: string): Uint8Array<ArrayBuffer> {
  if (!/^[A-Za-z0-9_-]*$/.test(s)) throw new Error('bad base64url')
  const b64 = s.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (s.length % 4)) % 4)
  const bin = atob(b64)
  const out = new Uint8Array(new ArrayBuffer(bin.length))
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out
}

function decodeJsonPart(s: string): Record<string, unknown> {
  const v = JSON.parse(new TextDecoder().decode(b64urlToBytes(s)))
  if (!v || typeof v !== 'object' || Array.isArray(v)) throw new Error('not an object')
  return v as Record<string, unknown>
}

export const defaultJwksFetcher: JwksFetcher = async (url) => {
  const res = await fetch(url, { headers: { accept: 'application/json' } })
  if (!res.ok) throw new Error(`JWKS ${res.status}`)
  return (await res.json()) as Jwks
}

type CacheEntry = { url: string; at: number; keys: Jwk[] }
let jwksCache: CacheEntry | null = null

/** 測試用：清掉 JWKS 快取。 */
export function resetJwksCache(): void {
  jwksCache = null
}

async function getJwks(url: string, fetcher: JwksFetcher, now: number, force: boolean): Promise<Jwk[]> {
  if (!force && jwksCache && jwksCache.url === url && now - jwksCache.at < JWKS_TTL_MS) return jwksCache.keys
  const j = await fetcher(url)
  const keys = Array.isArray(j?.keys) ? j.keys : []
  jwksCache = { url, at: now, keys }
  return keys
}

/**
 * 驗證 Access JWT。只接受 RS256、kid 對得上 JWKS 的金鑰；檢查簽章、exp／nbf（容許 60 秒誤差）、
 * aud（字串或陣列，要包含 cfg.aud）、iss（https://<teamDomain>）、email（不分大小寫等於 cfg.ownerEmail）。
 * kid 在快取裡找不到時會重抓一次 JWKS（金鑰輪替）。
 */
export async function verifyAccessJwt(
  token: string,
  cfg: AccessConfig,
  opts: { fetcher?: JwksFetcher; nowMs?: number } = {},
): Promise<VerifyResult> {
  const fetcher = opts.fetcher ?? defaultJwksFetcher
  const nowMs = opts.nowMs ?? Date.now()
  const now = Math.floor(nowMs / 1000)
  if (!cfg.teamDomain || !cfg.aud || !cfg.ownerEmail.trim()) return { ok: false, reason: 'access not configured' }
  if (!token || token.length > 8192) return { ok: false, reason: 'missing or oversized token' }
  const parts = token.split('.')
  if (parts.length !== 3 || parts.some((p) => p.length === 0)) return { ok: false, reason: 'malformed token' }

  let header: Record<string, unknown>, payload: Record<string, unknown>, sig: Uint8Array<ArrayBuffer>
  try {
    header = decodeJsonPart(parts[0])
    payload = decodeJsonPart(parts[1])
    sig = b64urlToBytes(parts[2])
  } catch {
    return { ok: false, reason: 'malformed token' }
  }
  if (header.alg !== 'RS256') return { ok: false, reason: 'alg must be RS256' }
  if (typeof header.kid !== 'string' || !header.kid) return { ok: false, reason: 'missing kid' }
  if (header.crit !== undefined) return { ok: false, reason: 'unsupported crit header' }

  const certsUrl = `https://${cfg.teamDomain}/cdn-cgi/access/certs`
  let jwk: Jwk | undefined
  try {
    jwk = (await getJwks(certsUrl, fetcher, nowMs, false)).find((k) => k.kid === header.kid)
    if (!jwk) jwk = (await getJwks(certsUrl, fetcher, nowMs, true)).find((k) => k.kid === header.kid)
  } catch {
    return { ok: false, reason: 'cannot fetch JWKS' }
  }
  if (!jwk) return { ok: false, reason: 'unknown kid' }
  if (jwk.kty !== 'RSA' || (jwk.alg !== undefined && jwk.alg !== 'RS256') || (jwk.use !== undefined && jwk.use !== 'sig')) {
    return { ok: false, reason: 'unusable key' }
  }

  let valid = false
  try {
    const key = await crypto.subtle.importKey(
      'jwk',
      { kty: 'RSA', n: jwk.n, e: jwk.e, alg: 'RS256', ext: true } as JsonWebKey,
      { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' },
      false,
      ['verify'],
    )
    const data = new TextEncoder().encode(`${parts[0]}.${parts[1]}`)
    valid = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, sig, data)
  } catch {
    return { ok: false, reason: 'bad key or signature' }
  }
  if (!valid) return { ok: false, reason: 'bad signature' }

  // ---- claims ----
  if (typeof payload.exp !== 'number' || now > payload.exp + CLOCK_SKEW_SEC) return { ok: false, reason: 'expired' }
  if (payload.nbf !== undefined && (typeof payload.nbf !== 'number' || now + CLOCK_SKEW_SEC < payload.nbf)) {
    return { ok: false, reason: 'not yet valid' }
  }
  if (payload.iat !== undefined && (typeof payload.iat !== 'number' || now + CLOCK_SKEW_SEC < payload.iat)) {
    return { ok: false, reason: 'issued in the future' }
  }
  const aud = payload.aud
  const auds = Array.isArray(aud) ? aud : [aud]
  if (!auds.some((a) => typeof a === 'string' && a === cfg.aud)) return { ok: false, reason: 'aud mismatch' }
  if (payload.iss !== `https://${cfg.teamDomain}`) return { ok: false, reason: 'iss mismatch' }
  const email = payload.email
  if (typeof email !== 'string' || !email || email.toLowerCase() !== cfg.ownerEmail.trim().toLowerCase()) {
    return { ok: false, reason: 'email not allowed' }
  }
  return { ok: true, email }
}

/** 從 Cookie 標頭取出 CF_Authorization。 */
export function cookieToken(cookieHeader: string | null | undefined): string | null {
  if (!cookieHeader) return null
  for (const part of cookieHeader.split(';')) {
    const i = part.indexOf('=')
    if (i < 0) continue
    if (part.slice(0, i).trim() === 'CF_Authorization') return part.slice(i + 1).trim() || null
  }
  return null
}
