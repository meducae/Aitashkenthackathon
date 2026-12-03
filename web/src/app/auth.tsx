/* eslint-disable react-refresh/only-export-components */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { ApiProblem, api, onUnauthorized, rawFetch, setCsrfToken } from '../api/client'
import type { components } from '../api/generated/openapi'

export type SessionUser = components['schemas']['UserOut']

interface AuthState {
  user: SessionUser | null
  loading: boolean
  can: (permission: string) => boolean
  signIn: (username: string, password: string) => Promise<SessionUser>
  /** One-click sign-in as the fictional judge persona of an IAM role (decision 51; 404 unless the deployment allows it). */
  signInAsJudge: (role: string) => Promise<SessionUser>
  signOut: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)
const SESSION_KEY = ['auth', 'session'] as const

async function fetchSession(): Promise<components['schemas']['SessionInfo'] | null> {
  try {
    const { data } = await api.GET('/api/v1/auth/session')
    return data ?? null
  } catch (error) {
    if (error instanceof ApiProblem && error.status === 401) return null
    throw error
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const session = useQuery({ queryKey: SESSION_KEY, queryFn: fetchSession, staleTime: 60_000, retry: false })

  useEffect(() => {
    setCsrfToken(session.data?.csrf_token ?? null)
  }, [session.data])

  useEffect(
    () =>
      onUnauthorized(() => {
        queryClient.setQueryData(SESSION_KEY, null)
      }),
    [queryClient],
  )

  const signIn = useCallback(
    async (username: string, password: string) => {
      const { data } = await api.POST('/api/v1/auth/login', { body: { username, password } })
      if (!data) throw new Error('empty login response')
      setCsrfToken(data.csrf_token)
      queryClient.setQueryData(SESSION_KEY, data)
      return data.user
    },
    [queryClient],
  )

  const signInAsJudge = useCallback(
    async (role: string) => {
      const response = await rawFetch('/api/v1/auth/judge-sign-in', { method: 'POST', body: JSON.stringify({ role }) })
      const data = (await response.json()) as components['schemas']['SessionInfo']
      setCsrfToken(data.csrf_token)
      queryClient.setQueryData(SESSION_KEY, data)
      return data.user
    },
    [queryClient],
  )

  const signOut = useCallback(async () => {
    try {
      await api.POST('/api/v1/auth/logout')
    } finally {
      setCsrfToken(null)
      queryClient.clear()
      queryClient.setQueryData(SESSION_KEY, null)
    }
  }, [queryClient])

  const value = useMemo<AuthState>(() => {
    const user = session.data?.user ?? null
    const permissions = new Set(user?.permissions ?? [])
    return {
      user,
      loading: session.isPending,
      can: (permission: string) => permissions.has(permission),
      signIn,
      signInAsJudge,
      signOut,
    }
  }, [session.data, session.isPending, signIn, signInAsJudge, signOut])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth outside AuthProvider')
  return ctx
}

/** Route guard: unauthenticated users go to /kirish and come back afterwards. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <div className="ws-boot" role="status" aria-live="polite" aria-label="Sessiya tekshirilmoqda" />
  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/kirish?next=${next}`} replace />
  }
  return <>{children}</>
}
