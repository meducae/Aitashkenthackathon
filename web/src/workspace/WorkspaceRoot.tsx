/**
 * Everything only the signed-in workspace needs, loaded lazily so the public intro page stays light:
 * react-aria's locale provider (Uzbek-style number and date parsing), toasts, the auth guard and the shell.
 */
import { I18nProvider } from 'react-aria-components'
import { RequireAuth } from '../app/auth'
import { ToastProvider } from '../design-system/components/Toaster'
import { WorkspaceLayout } from './WorkspaceLayout'

export default function WorkspaceRoot() {
  return (
    <I18nProvider locale="ru-UZ">
      <ToastProvider>
        <RequireAuth>
          <WorkspaceLayout />
        </RequireAuth>
      </ToastProvider>
    </I18nProvider>
  )
}
