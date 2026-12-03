/**
 * Everything only the signed-in workspace needs, loaded lazily so the public intro page stays light:
 * react-aria's locale provider (day-first dates, decimal-comma numbers), toasts, the auth guard and the shell.
 */
import { I18nProvider } from 'react-aria-components'
import { RequireAuth } from '../app/auth'
import { ToastProvider } from '../design-system/components/Toaster'
import { WorkspaceLayout } from './WorkspaceLayout'

export default function WorkspaceRoot() {
  return (
    // en-FI, not ru-UZ or uz: Chrome ships no Uzbek locale data (uz falls back to yyyy-mm-dd dates and 12,345.5
    // numbers), and ru put Russian placeholders and labels into the Uzbek UI. en-FI gives day-first dates, space
    // grouping and a decimal comma as in lib/format (number fields parse "0,5"), weeks from Monday, and neutral
    // English aria strings (react-aria has no Uzbek strings).
    <I18nProvider locale="en-FI">
      <ToastProvider>
        <RequireAuth>
          <WorkspaceLayout />
        </RequireAuth>
      </ToastProvider>
    </I18nProvider>
  )
}
