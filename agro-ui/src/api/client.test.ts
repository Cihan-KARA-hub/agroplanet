import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, request, setUserIdProvider } from './client'

function mockFetch(status: number, body?: unknown) {
  const fn = vi.fn().mockResolvedValue(
    new Response(body === undefined ? null : JSON.stringify(body), { status }),
  )
  vi.stubGlobal('fetch', fn)
  return fn
}

afterEach(() => {
  vi.unstubAllGlobals()
  setUserIdProvider(() => null)
})

describe('request', () => {
  it('kullanıcı kimliğini ve JSON gövdesini gönderir', async () => {
    setUserIdProvider(() => 7)
    const fetch = mockFetch(201, { id: 1 })
    const out = await request<{ id: number }>('POST', '/api/fields', { name: 'x' })
    expect(out).toEqual({ id: 1 })
    const [, init] = fetch.mock.calls[0]
    expect(init.headers['X-User-Id']).toBe('7')
    expect(init.headers['Content-Type']).toBe('application/json')
    expect(init.body).toBe('{"name":"x"}')
  })

  it('asUser oturumdaki kullanıcının yerine geçer', async () => {
    setUserIdProvider(() => 7)
    const fetch = mockFetch(200, {})
    await request('GET', '/api/users/me', undefined, { asUser: 42 })
    expect(fetch.mock.calls[0][1].headers['X-User-Id']).toBe('42')
  })

  it('problem detail gövdesini ApiError olarak verir', async () => {
    mockFetch(400, { status: 400, detail: 'İstekte geçersiz alanlar var.', errors: { name: 'boş değer olamaz' } })
    const err = (await request('POST', '/api/fields', {}).catch((e: unknown) => e)) as ApiError
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(400)
    expect(err.message).toBe('İstekte geçersiz alanlar var.')
    expect(err.fieldErrors).toEqual({ name: 'boş değer olamaz' })
  })

  it('204 cevabında gövde beklemez', async () => {
    mockFetch(204)
    await expect(request('DELETE', '/api/fields/1')).resolves.toBeUndefined()
  })

  it('sunucuya ulaşılamazsa anlaşılır hata verir', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const err = (await request('GET', '/api/fields').catch((e: unknown) => e)) as ApiError
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(0)
  })
})
