/**
 * Administration API calls (/api/v1/admin/*, /api/v1/ops/jobs). Users and roles need `admin.users`, the audit log and
 * its chain check `admin.audit`, system status `admin.system`. The server enforces every permission and every guard
 * (no self-demotion, no self-deactivation, password strength); the screen shows what it answers.
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiProblem, getJson, rawFetch } from '../../api/client'
import type { components } from '../../api/generated/openapi'

type Schemas = components['schemas']
export type AdminUser = Schemas['AdminUserOut']
export type AdminUserCreate = Schemas['AdminUserCreate']
export type AdminUserPatch = Schemas['AdminUserPatch']
export type RolesMatrix = Schemas['RolesMatrix']
export type Role = Schemas['RoleOut']
export type AuditEvent = Schemas['AuditEventOut']
export type SystemStatus = Schemas['SystemStatus']
export type Job = Schemas['JobOut']

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

/** GET /admin/audit/verify (untyped in the OpenAPI document): the chain check from the first event. */
export interface AuditVerification {
  ok: boolean
  checked: number
  /** id of the first event whose hash or link does not match */
  broken_at?: number
}

export interface AuditFilters {
  action?: string
  actor?: string
  outcome?: string
  since?: string
  until?: string
}

const ADMIN = '/api/v1/admin'
export const USERS_PAGE = 50
export const AUDIT_PAGE = 100
export const JOBS_PAGE = 20

export const adminKeys = {
  users: ['admin', 'users'] as const,
  roles: ['admin', 'roles'] as const,
  audit: ['admin', 'audit'] as const,
  verify: ['admin', 'audit', 'verify'] as const,
  system: ['admin', 'system'] as const,
  jobs: ['admin', 'jobs'] as const,
}

export function isForbidden(error: unknown): boolean {
  return error instanceof ApiProblem && error.status === 403
}

/** Client errors are answers, not outages: retry only server errors, twice. */
const retry = (count: number, error: unknown) => !(error instanceof ApiProblem && error.status < 500) && count < 2

async function sendJson<T>(method: 'POST' | 'PATCH', path: string, body: unknown): Promise<T | null> {
  const response = await rawFetch(path, { method, body: JSON.stringify(body) })
  return response.status === 204 ? null : ((await response.json()) as T)
}

export function useUsers(q: string, offset: number) {
  return useQuery({
    queryKey: [...adminKeys.users, q, offset],
    queryFn: () => getJson<Page<AdminUser>>(`${ADMIN}/users`, { q, limit: USERS_PAGE, offset }),
    placeholderData: keepPreviousData,
    retry,
  })
}

export function useRoles() {
  return useQuery({ queryKey: adminKeys.roles, queryFn: () => getJson<RolesMatrix>(`${ADMIN}/roles`), retry, staleTime: Infinity })
}

export function useCreateUser() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: AdminUserCreate) => sendJson<AdminUser>('POST', `${ADMIN}/users`, body),
    onSuccess: () => client.invalidateQueries({ queryKey: adminKeys.users }),
  })
}

export function usePatchUser() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, patch }: { id: string; patch: AdminUserPatch }) => sendJson<AdminUser>('PATCH', `${ADMIN}/users/${id}`, patch),
    onSuccess: () => client.invalidateQueries({ queryKey: adminKeys.users }),
  })
}

export function useResetPassword() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, password }: { id: string; password: string }) =>
      sendJson<null>('POST', `${ADMIN}/users/${id}/password`, { new_password: password }),
    onSuccess: () => client.invalidateQueries({ queryKey: adminKeys.users }),
  })
}

export function useAudit(filters: AuditFilters, offset: number) {
  return useQuery({
    queryKey: [...adminKeys.audit, filters, offset],
    queryFn: () => getJson<Page<AuditEvent>>(`${ADMIN}/audit`, { ...filters, limit: AUDIT_PAGE, offset }),
    placeholderData: keepPreviousData,
    retry,
  })
}

/** The chain check reads every event, so it runs only when the administrator asks for it. */
export function useAuditVerify() {
  return useMutation({ mutationFn: () => getJson<AuditVerification>(`${ADMIN}/audit/verify`) })
}

export function useSystem() {
  return useQuery({ queryKey: adminKeys.system, queryFn: () => getJson<SystemStatus>(`${ADMIN}/system`), retry, refetchInterval: 30_000 })
}

/** Jobs of one status, newest first (the server's order). */
export function useJobs(status: 'queued' | 'running' | 'failed') {
  return useQuery({
    queryKey: [...adminKeys.jobs, status],
    queryFn: () => getJson<Page<Job>>('/api/v1/ops/jobs', { status, limit: JOBS_PAGE }),
    retry,
    refetchInterval: 30_000,
  })
}
