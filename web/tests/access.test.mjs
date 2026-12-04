// Access JWT 驗證的單元測試：node --test（Node 24 會直接剝除 _jwt.ts 的型別，不需要額外套件）。
import { test, beforeEach } from 'node:test'
import assert from 'node:assert/strict'
import { verifyAccessJwt, resetJwksCache, cookieToken } from '../functions/api/_jwt.ts'

const TEAM = 'team.example.cloudflareaccess.com'
const AUD = 'aud-tag-123'
const OWNER = 'owner@example.com'
const CFG = { teamDomain: TEAM, aud: AUD, ownerEmail: OWNER }
const NOW = Date.UTC(2026, 11, 2, 12, 0, 0)
const nowSec = Math.floor(NOW / 1000)

const enc = new TextEncoder()
const b64u = (bytes) => Buffer.from(bytes).toString('base64url')
const b64uJson = (o) => b64u(enc.encode(JSON.stringify(o)))

async function makeKey(kid) {
  const pair = await crypto.subtle.generateKey(
    { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' },
    true, ['sign', 'verify'],
  )
  const jwk = await crypto.subtle.exportKey('jwk', pair.publicKey)
  return { kid, privateKey: pair.privateKey, jwk: { kid, kty: 'RSA', alg: 'RS256', use: 'sig', n: jwk.n, e: jwk.e } }
}

const K1 = await makeKey('k1')
const K2 = await makeKey('k2') // 不在 JWKS 裡

async function sign(payload, { key = K1, header = {} } = {}) {
  const h = b64uJson({ alg: 'RS256', kid: key.kid, typ: 'JWT', ...header })
  const p = b64uJson(payload)
  const sig = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', key.privateKey, enc.encode(`${h}.${p}`))
  return `${h}.${p}.${b64u(new Uint8Array(sig))}`
}

const good = (over = {}) => ({
  aud: [AUD], iss: `https://${TEAM}`, email: OWNER, exp: nowSec + 3600, nbf: nowSec - 10, iat: nowSec - 10, sub: 'x', ...over,
})

let fetchCount = 0
const fetcher = async (url) => {
  fetchCount++
  assert.equal(url, `https://${TEAM}/cdn-cgi/access/certs`)
  return { keys: [K1.jwk] }
}
const verify = (tok, cfg = CFG) => verifyAccessJwt(tok, cfg, { fetcher, nowMs: NOW })

beforeEach(() => { resetJwksCache(); fetchCount = 0 })

test('valid token passes; email case-insensitive; aud as string', async () => {
  assert.deepEqual(await verify(await sign(good())), { ok: true, email: OWNER })
  assert.equal((await verify(await sign(good({ email: 'Owner@Example.COM' })))).ok, true)
  assert.equal((await verify(await sign(good({ aud: AUD })))).ok, true)
  assert.equal((await verify(await sign(good()), { ...CFG, ownerEmail: 'OWNER@example.com' })).ok, true)
})

test('JWKS is cached', async () => {
  await verify(await sign(good()))
  await verify(await sign(good()))
  assert.equal(fetchCount, 1)
})

test('rejects alg none / HS256 / missing kid / unknown kid', async () => {
  const p = b64uJson(good())
  const none = `${b64uJson({ alg: 'none', kid: 'k1' })}.${p}.x`
  assert.equal((await verify(none)).ok, false)
  const unsigned = `${b64uJson({ alg: 'none', kid: 'k1' })}.${p}.`
  assert.equal((await verify(unsigned)).ok, false)
  // HS256 用公開金鑰的 n 當 HMAC 密鑰（典型的 alg confusion 攻擊）
  const hKey = await crypto.subtle.importKey('raw', enc.encode(K1.jwk.n), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'])
  const hh = b64uJson({ alg: 'HS256', kid: 'k1' })
  const hs = await crypto.subtle.sign('HMAC', hKey, enc.encode(`${hh}.${p}`))
  assert.equal((await verify(`${hh}.${p}.${b64u(new Uint8Array(hs))}`)).reason, 'alg must be RS256')
  assert.equal((await verify(await sign(good(), { header: { kid: undefined } }))).reason, 'missing kid')
  assert.equal((await verify(await sign(good(), { key: K2 }))).reason, 'unknown kid')
  assert.equal(fetchCount, 1 + 1) // unknown kid 會強制重抓一次
})

test('rejects bad signature (payload tampered, or signed by another key under a known kid)', async () => {
  const tok = await sign(good())
  const [h, , s] = tok.split('.')
  assert.equal((await verify(`${h}.${b64uJson(good({ email: OWNER }))}x.${s}`)).ok, false)
  assert.equal((await verify(`${h}.${b64uJson(good({ sub: 'other' }))}.${s}`)).reason, 'bad signature')
  const forged = await sign(good(), { key: { ...K2, kid: 'k1' } })
  assert.equal((await verify(forged)).reason, 'bad signature')
})

test('exp / nbf with 60s skew', async () => {
  assert.equal((await verify(await sign(good({ exp: nowSec - 30 })))).ok, true)
  assert.equal((await verify(await sign(good({ exp: nowSec - 61 })))).reason, 'expired')
  assert.equal((await verify(await sign(good({ exp: undefined })))).reason, 'expired')
  assert.equal((await verify(await sign(good({ nbf: nowSec + 30 })))).ok, true)
  assert.equal((await verify(await sign(good({ nbf: nowSec + 120 })))).reason, 'not yet valid')
})

test('aud / iss / email', async () => {
  assert.equal((await verify(await sign(good({ aud: ['other'] })))).reason, 'aud mismatch')
  assert.equal((await verify(await sign(good({ aud: 'other' })))).reason, 'aud mismatch')
  assert.equal((await verify(await sign(good({ aud: undefined })))).reason, 'aud mismatch')
  assert.equal((await verify(await sign(good({ aud: ['x', AUD] })))).ok, true)
  assert.equal((await verify(await sign(good({ iss: 'https://evil.cloudflareaccess.com' })))).reason, 'iss mismatch')
  assert.equal((await verify(await sign(good({ iss: TEAM })))).reason, 'iss mismatch')
  assert.equal((await verify(await sign(good({ email: 'someone@example.com' })))).reason, 'email not allowed')
  assert.equal((await verify(await sign(good({ email: undefined })))).reason, 'email not allowed')
  assert.equal((await verify(await sign(good({ email: `${OWNER}.evil` })))).reason, 'email not allowed')
})

test('missing config / malformed input fail closed', async () => {
  assert.equal((await verify(await sign(good()), { ...CFG, ownerEmail: '' })).ok, false)
  assert.equal((await verify(await sign(good()), { ...CFG, aud: '' })).ok, false)
  for (const t of ['', 'a.b', 'a.b.c.d', '!!.??.**', `${b64uJson([1])}.${b64uJson(good())}.x`]) {
    assert.equal((await verify(t)).ok, false, t)
  }
  const failing = async () => { throw new Error('down') }
  assert.equal((await verifyAccessJwt(await sign(good()), CFG, { fetcher: failing, nowMs: NOW })).reason, 'cannot fetch JWKS')
})

test('cookieToken', () => {
  assert.equal(cookieToken('a=1; CF_Authorization=tok.en.x; b=2'), 'tok.en.x')
  assert.equal(cookieToken('XCF_Authorization=nope'), null)
  assert.equal(cookieToken(null), null)
})
