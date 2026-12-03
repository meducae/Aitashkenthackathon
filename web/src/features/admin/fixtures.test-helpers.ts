/**
 * Recorded API responses for the administration tests: GET/POST/PATCH /api/v1/admin/* and GET /api/v1/ops/jobs on a
 * throwaway database (platform/v1 75e99fd), recorded on 2026-12-02 through the real API as a throwaway administrator,
 * in request order: create rec-reviewer, list, change its roles, list again, a refused password. Trimmed only: the audit page keeps the non-login events and six logins (its `total` is the recorded one). No value
 * was edited.
 */
import { vi } from 'vitest'
import audit from './fixtures/audit.json'
import auditDenied from './fixtures/audit-denied.json'
import jobsEmpty from './fixtures/jobs-empty.json'
import problemWeakPassword from './fixtures/problem-weak-password.json'
import roles from './fixtures/roles.json'
import system from './fixtures/system.json'
import userCreated from './fixtures/user-created.json'
import userRolesChanged from './fixtures/user-roles-changed.json'
import users from './fixtures/users.json'
import usersAfter from './fixtures/users-after.json'
import verify from './fixtures/verify.json'
import type { AdminUser, AuditEvent, AuditVerification, Job, Page, RolesMatrix, SystemStatus } from './api'

const as = <T>(value: unknown) => value as T

export const REC = {
  audit: as<Page<AuditEvent>>(audit),
  auditDenied: as<Page<AuditEvent>>(auditDenied),
  jobsEmpty: as<Page<Job>>(jobsEmpty),
  problemWeakPassword,
  roles: as<RolesMatrix>(roles),
  system: as<SystemStatus>(system),
  userCreated: as<AdminUser>(userCreated),
  userRolesChanged: as<AdminUser>(userRolesChanged),
  users: as<Page<AdminUser>>(users),
  usersAfter: as<Page<AdminUser>>(usersAfter),
  verify: as<AuditVerification>(verify),
}

export const userNamed = (name: string) => REC.users.items.find((u) => u.username === name)!

export interface Call {
  method: string
  url: URL
  body: unknown
}

export type Handler = (call: Call) => { status?: number; body: unknown } | undefined

/** The recorded responses by route; `undefined` for a route the recordings do not cover (the stub answers 404). */
export const recorded: Handler = ({ method, url }) => {
  const p = url.pathname.replace('/api/v1', '')
  if (p === '/admin/roles') return { body: REC.roles }
  if (p === '/admin/users' && method === 'GET') return { body: REC.users }
  if (p === '/admin/users' && method === 'POST') return { status: 201, body: REC.userCreated }
  if (/^\/admin\/users\/[^/]+$/.test(p) && method === 'PATCH') return { body: REC.userRolesChanged }
  if (p === '/admin/audit') return { body: url.searchParams.get('outcome') === 'denied' ? REC.auditDenied : REC.audit }
  if (p === '/admin/audit/verify') return { body: REC.verify }
  if (p === '/admin/system') return { body: REC.system }
  if (p === '/ops/jobs') return { body: REC.jobsEmpty }
  return undefined
}

/** Replaces fetch with the handler; returns the calls made. Unknown routes answer a 404 problem. */
export function stubApi(handler: Handler = recorded) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const url = new URL(typeof input === 'string' ? input : input instanceof URL ? input.href : input.url, 'http://localhost')
      const method = (init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase()
      const raw = init?.body ?? null
      const call = { method, url, body: typeof raw === 'string' && raw ? JSON.parse(raw) : null }
      calls.push(call)
      const answer = handler(call) ?? { status: 404, body: { title: 'Topilmadi', status: 404, detail: url.pathname, code: 'not_found' } }
      const status = answer.status ?? 200
      return new Response(status === 204 ? null : JSON.stringify(answer.body), {
        status,
        headers: { 'Content-Type': status >= 400 ? 'application/problem+json' : 'application/json' },
      })
    }),
  )
  return calls
}
