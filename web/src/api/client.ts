/**
 * The one HTTP client. Typed from the server's OpenAPI document (src/api/generated/openapi.ts, `npm run gen:api`).
 *
 * - Sends the session cookie (same origin through the Vite proxy / reverse proxy).
 * - Adds the per-session CSRF token to every unsafe request.
 * - Turns RFC 9457 problem responses into `ApiProblem` with the stable `code` and the request id.
 * - A 401 clears the session and notifies the auth provider, which sends the user to /kirish.
 */
import createClient, { type Middleware } from 'openapi-fetch'
import type { paths } from './generated/openapi'

export interface ProblemBody {
  type?: string
  title: string
  status: number
  detail: string
  code: string
  request_id?: string | null
  errors?: { loc: (string | number)[]; msg: string; type: string }[]
  [key: string]: unknown
}

export class ApiProblem extends Error {
  readonly status: number
  readonly code: string
  readonly requestId?: string | null
  readonly body: ProblemBody

  constructor(body: ProblemBody) {
    super(body.detail || body.title)
    this.name = 'ApiProblem'
    this.status = body.status
    this.code = body.code
    this.requestId = body.request_id
    this.body = body
  }
}

let csrfToken: string | null = null
const unauthorizedListeners = new Set<() => void>()

export function setCsrfToken(token: string | null) {
  csrfToken = token
}

export function onUnauthorized(listener: () => void): () => void {
  unauthorizedListeners.add(listener)
  return () => unauthorizedListeners.delete(listener)
}

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

async function toProblem(response: Response): Promise<ApiProblem> {
  let body: ProblemBody
  try {
    body = (await response.clone().json()) as ProblemBody
  } catch {
    body = {
      title: response.statusText || 'Xatolik',
      status: response.status,
      detail: 'Server javobini o‘qib bo‘lmadi.',
      code: 'unreadable_response',
    }
  }
  if (!body.code) body.code = `http_${response.status}`
  return new ApiProblem(body)
}

const middleware: Middleware = {
  onRequest({ request }) {
    if (UNSAFE.has(request.method) && csrfToken) request.headers.set('X-CSRF-Token', csrfToken)
    return request
  },
  async onResponse({ response, request }) {
    if (response.ok) return response
    if (response.status === 401 && !new URL(request.url).pathname.endsWith('/auth/login')) {
      setCsrfToken(null)
      unauthorizedListeners.forEach((l) => l())
    }
    throw await toProblem(response)
  },
}

export const api = createClient<paths>({ baseUrl: '', credentials: 'same-origin' })
api.use(middleware)

/**
 * For endpoints that are not plain JSON (SSE streams, file downloads) or not in the OpenAPI document yet.
 * Same CSRF, credentials and problem handling as `api`.
 */
export async function rawFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  const method = (init.method ?? 'GET').toUpperCase()
  if (UNSAFE.has(method) && csrfToken) headers.set('X-CSRF-Token', csrfToken)
  if (init.body && typeof init.body === 'string' && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(path, { ...init, headers, credentials: 'same-origin' })
  if (response.ok) return response
  if (response.status === 401) {
    setCsrfToken(null)
    unauthorizedListeners.forEach((l) => l())
  }
  throw await toProblem(response)
}

/** GET a JSON endpoint by path with query parameters (lists repeat the key), returning the parsed body. */
export async function getJson<T>(path: string, query?: Record<string, unknown>): Promise<T> {
  const url = new URL(path, window.location.origin)
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null || value === '') continue
      if (Array.isArray(value)) value.forEach((v) => url.searchParams.append(key, String(v)))
      else url.searchParams.set(key, String(value))
    }
  }
  const response = await rawFetch(url.pathname + url.search)
  return (await response.json()) as T
}

/** Uzbek message for a failed request, with the request id so a user can quote it. */
export function problemMessage(error: unknown): string {
  if (error instanceof ApiProblem) {
    const suffix = error.requestId ? ` (so‘rov: ${error.requestId.slice(0, 8)})` : ''
    return `${error.message}${suffix}`
  }
  if (error instanceof Error && error.name === 'AbortError') return 'So‘rov bekor qilindi.'
  return 'Server bilan bog‘lanib bo‘lmadi. Tarmoqni tekshiring va qayta urinib ko‘ring.'
}
