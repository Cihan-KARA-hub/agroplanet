// A thin layer over fetch: identity header, JSON, RFC 9457 error body.

/** The error the server returns: a general message + per-field messages. */
export class ApiError extends Error {
  readonly status: number
  readonly fieldErrors: Record<string, string>

  constructor(status: number, message: string, fieldErrors: Record<string, string> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fieldErrors = fieldErrors
  }
}

type UserIdProvider = () => number | null

let currentUserId: UserIdProvider = () => null

/** Connects the identity source (see auth/CurrentUser). When authentication arrives only this place changes. */
export function setUserIdProvider(provider: UserIdProvider): void {
  currentUserId = provider
}

interface ProblemDetail {
  title?: string
  detail?: string
  errors?: Record<string, string>
}

export interface RequestOptions {
  /** On behalf of this user instead of the one in the session (e.g. to verify the user at login). */
  asUser?: number
}

export async function request<T>(method: string, path: string, body?: unknown,
                                 options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  const userId = options.asUser ?? currentUserId()
  if (userId != null) headers['X-User-Id'] = String(userId)
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Sunucuya ulaşılamadı. agro-web çalışıyor mu?')
  }

  if (!response.ok) {
    const problem = await readJson<ProblemDetail>(response)
    throw new ApiError(
      response.status,
      problem?.detail ?? problem?.title ?? `İstek başarısız (${response.status})`,
      problem?.errors ?? {},
    )
  }
  if (response.status === 204) return undefined as T
  return (await readJson<T>(response)) as T
}

/** Binary content (e.g. map images that need identity): since <img> cannot send headers, fetch + blob. */
export async function fetchBlob(path: string): Promise<Blob> {
  const headers: Record<string, string> = {}
  const userId = currentUserId()
  if (userId != null) headers['X-User-Id'] = String(userId)
  const response = await fetch(path, { headers })
  if (!response.ok) throw new ApiError(response.status, `Görsel yüklenemedi (${response.status})`)
  return response.blob()
}

async function readJson<T>(response: Response): Promise<T | null> {
  const text = await response.text()
  if (!text) return null
  try {
    return JSON.parse(text) as T
  } catch {
    return null
  }
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) => request<T>('GET', path, undefined, options),
  post: <T>(path: string, body: unknown) => request<T>('POST', path, body),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body: unknown) => request<T>('PATCH', path, body),
  delete: (path: string) => request<void>('DELETE', path),
}
