/**
 * Lazily loaded app roots and pages: the login page, the signed-in workspace and its home load only when a route needs
 * them, which keeps the public page's first chunk inside its budget.
 */
import { lazy } from 'react'
import { Boot } from './Boot'
import { loadWorkspaceRoot } from './workspaceLoader'

const WorkspaceRoot = lazy(loadWorkspaceRoot)
const LoginPage = lazy(() => import('../pages/LoginPage').then((m) => ({ default: m.LoginPage })))
const WorkspaceHome = lazy(() => import('../workspace/WorkspaceHome').then((m) => ({ default: m.WorkspaceHome })))

export function WorkspaceRootLazy() {
  return (
    <Boot splash>
      <WorkspaceRoot />
    </Boot>
  )
}

export function LoginPageLazy() {
  return (
    <Boot>
      <LoginPage />
    </Boot>
  )
}

export function WorkspaceHomeLazy() {
  return (
    <Boot>
      <WorkspaceHome />
    </Boot>
  )
}
