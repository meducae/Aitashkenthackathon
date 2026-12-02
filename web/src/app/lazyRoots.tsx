/** Lazily loaded app roots: the login page and the signed-in workspace load only when a route needs them. */
import { lazy } from 'react'
import { Boot } from './Boot'

const WorkspaceRoot = lazy(() => import('../workspace/WorkspaceRoot'))
const LoginPage = lazy(() => import('../pages/LoginPage').then((m) => ({ default: m.LoginPage })))

export function WorkspaceRootLazy() {
  return (
    <Boot>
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
