/**
 * Boshqaruv (/boshqaruv): users and roles, the audit log with its chain check, and system status. Each tab needs its
 * own admin.* permission and the page lists only the tabs the user holds; the server enforces the same permissions.
 * The tab is part of the URL (?bolim=…).
 */
import { useSearchParams } from 'react-router'
import { useAuth } from '../../app/auth'
import { PageHeader, PermissionDenied, Tabs } from '../../design-system/components'
import { AuditPanel } from './AuditPanel'
import { ADMIN_TABS, type AdminTab } from './model'
import { SystemPanel } from './SystemPanel'
import { UsersPanel } from './UsersPanel'
import styles from './Admin.module.css'

const PANELS: Record<AdminTab, () => React.ReactElement> = {
  foydalanuvchilar: () => <UsersPanel />,
  audit: () => <AuditPanel />,
  tizim: () => <SystemPanel />,
}

export default function AdminPage() {
  const { can } = useAuth()
  const [params, setParams] = useSearchParams()
  const tabs = ADMIN_TABS.filter((t) => can(t.permission))

  if (tabs.length === 0) {
    return (
      <div className={styles.page}>
        {/* The page keeps its heading for a user without the permission (directive 14 §8 audit, D2). */}
        <PageHeader eyebrow="Tizim" title="Boshqaruv" />
        <PermissionDenied
          title="Boshqaruv: ruxsat yo‘q"
          description="Bu sahifa uchun admin.users, admin.audit yoki admin.system huquqlaridan biri kerak."
        />
      </div>
    )
  }

  const raw = params.get('bolim')
  const tab = tabs.find((t) => t.id === raw)?.id ?? tabs[0].id
  const setTab = (key: string) => {
    const next = new URLSearchParams()
    if (key !== tabs[0].id) next.set('bolim', key)
    setParams(next)
  }

  return (
    <div className={styles.page}>
      <PageHeader
        eyebrow="Tizim"
        title="Boshqaruv"
        description="Foydalanuvchilar va rollar, audit jurnali va uning zanjiri, tizim holati. Har bir o‘zgarish serverda tekshiriladi va audit jurnaliga yoziladi."
      />
      <Tabs
        label="Boshqaruv bo‘limlari"
        selectedKey={tab}
        onSelectionChange={setTab}
        items={tabs.map((t) => ({ id: t.id, label: t.label, content: PANELS[t.id]() }))}
      />
    </div>
  )
}
