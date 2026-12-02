import { Navigate } from 'react-router'
import { useAuth } from '../app/auth'
import { homeFor } from './nav'

/** /ish: the first workspace area the signed-in user may open. */
export function WorkspaceHome() {
  const { can } = useAuth()
  return <Navigate to={homeFor(can)} replace />
}
