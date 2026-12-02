/**
 * Users and roles (admin.users): the user list with search, a new account, and for one user role changes,
 * deactivation or reactivation and a temporary password. Every change that revokes sessions asks first and says so.
 */
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { problemMessage } from '../../api/client'
import { useAuth } from '../../app/auth'
import {
  Badge,
  Button,
  Checkbox,
  ConfirmDialog,
  DescriptionList,
  Dialog,
  Notice,
  Pagination,
  Section,
  Table,
  TextField,
  type TableColumn,
} from '../../design-system/components'
import { formatDateTime, formatNumber } from '../../lib/format'
import {
  USERS_PAGE,
  useCreateUser,
  usePatchUser,
  useResetPassword,
  useRoles,
  useUsers,
  type AdminUser,
  type AdminUserPatch,
  type Role,
} from './api'
import { accountStates, orderedRoles, roleName, sameRoles } from './model'
import { queryState } from './QueryState'
import styles from './Admin.module.css'

const SESSIONS_REVOKED = 'Foydalanuvchining barcha faol seanslari darhol bekor qilinadi: u qayta kirishi kerak bo‘ladi.'

function RoleBadges({ codes, roles }: { codes: readonly string[]; roles: readonly Role[] | undefined }) {
  if (!codes.length) return <span className={styles.muted}>Rol yo‘q</span>
  return (
    <span className={styles.badges}>
      {codes.map((c) => (
        <Badge key={c} tone="neutral" size="sm">
          {roleName(roles, c)}
        </Badge>
      ))}
    </span>
  )
}

function StateBadges({ user }: { user: AdminUser }) {
  // A lock counts as in force if it ends after the moment the badge first rendered.
  const [now] = useState(() => new Date())
  return (
    <span className={styles.badges}>
      {accountStates(user, now).map((s) => (
        <Badge key={s.label} tone={s.tone} icon={s.icon} size="sm">
          {s.label}
        </Badge>
      ))}
    </span>
  )
}

function RolePicker({
  roles,
  value,
  onChange,
  legend,
}: {
  roles: readonly Role[]
  value: ReadonlySet<string>
  onChange: (next: Set<string>) => void
  legend: string
}) {
  return (
    <fieldset className={styles.roles}>
      <legend>{legend}</legend>
      {roles.map((r) => (
        <Checkbox
          key={r.code}
          isSelected={value.has(r.code)}
          description={r.description}
          onChange={(on) => {
            const next = new Set(value)
            if (on) next.add(r.code)
            else next.delete(r.code)
            onChange(next)
          }}
        >
          {r.name}
        </Checkbox>
      ))}
    </fieldset>
  )
}

type Pending = { kind: 'roles'; roles: string[] } | { kind: 'active'; active: boolean } | { kind: 'password'; password: string }

function UserEditor({ user, roles, onChanged }: { user: AdminUser; roles: readonly Role[]; onChanged: (u: AdminUser) => void }) {
  const { user: me } = useAuth()
  const self = me?.id === user.id
  const patch = usePatchUser()
  const reset = useResetPassword()
  // Edits belong to the roles they started from: when the server reports other roles for this user, they restart.
  const serverRoles = user.roles.join('|')
  const [edit, setEdit] = useState(() => ({ base: serverRoles, chosen: new Set(user.roles) }))
  const chosen = edit.base === serverRoles ? edit.chosen : new Set(user.roles)
  const setChosen = (next: Set<string>) => setEdit({ base: serverRoles, chosen: next })
  const [password, setPassword] = useState('')
  const panel = useRef<HTMLDivElement>(null)
  // Opening a user moves focus to its editor, below a long table.
  useEffect(() => panel.current?.focus(), [])
  const [pending, setPending] = useState<Pending | null>(null)
  const [done, setDone] = useState<string | null>(null)

  const nextRoles = orderedRoles(roles, chosen)
  const rolesChanged = !sameRoles(nextRoles, user.roles)

  const confirm = async () => {
    if (!pending) return
    try {
      if (pending.kind === 'password') {
        await reset.mutateAsync({ id: user.id, password: pending.password })
        setPassword('')
        setDone('Vaqtinchalik parol o‘rnatildi; seanslar bekor qilindi.')
        return
      }
      const body: AdminUserPatch = pending.kind === 'roles' ? { roles: pending.roles } : { is_active: pending.active }
      const updated = await patch.mutateAsync({ id: user.id, patch: body })
      if (updated) onChanged(updated)
      setDone(
        pending.kind === 'roles'
          ? 'Rollar saqlandi; seanslar bekor qilindi.'
          : pending.active
            ? 'Hisob qayta yoqildi.'
            : 'Hisob o‘chirildi; seanslar bekor qilindi.',
      )
    } catch (error) {
      return { ok: false as const, message: problemMessage(error) }
    }
  }

  const consequence =
    (pending?.kind === 'active' && pending.active
      ? 'Foydalanuvchi o‘z paroli bilan yana kira oladi. Amal audit jurnaliga yoziladi.'
      : pending?.kind === 'active'
        ? `Hisob tizimga kira olmaydi. ${SESSIONS_REVOKED} Hisobni keyin qayta yoqish mumkin; amal audit jurnaliga yoziladi.`
        : pending?.kind === 'password'
          ? `${SESSIONS_REVOKED} U yangi parol bilan kirib, uni darhol almashtiradi. Amal audit jurnaliga yoziladi.`
          : `${SESSIONS_REVOKED} Amal audit jurnaliga yoziladi.`) +
    // Role and password changes revoke the target's sessions, including your own when the target is you.
    (self && pending?.kind !== 'active' ? ' Bu sizning hisobingiz: siz ham tizimdan chiqarilasiz.' : '')

  return (
    <div ref={panel} tabIndex={-1} role="group" aria-label={`${user.username}: boshqaruv`} className={styles.editor}>
    <Section title={`${user.display_name} (${user.username})`} level={3}>
      <div className={styles.stack}>
        <StateBadges user={user} />
        <DescriptionList
          items={[
            { id: 'email', term: 'E-pochta', description: user.email ?? '—' },
            { id: 'created', term: 'Yaratilgan', description: formatDateTime(user.created_at) },
            { id: 'login', term: 'Oxirgi kirish', description: user.last_login_at ? formatDateTime(user.last_login_at) : 'Hali kirmagan' },
            ...(user.locked_until ? [{ id: 'locked', term: 'Bloklov muddati', description: formatDateTime(user.locked_until) }] : []),
          ]}
        />
        {self && (
          <Notice tone="info" live="off">
            Bu sizning hisobingiz: server o‘zingizdan administrator rolini olishga va hisobingizni o‘chirishga ruxsat bermaydi.
            Rollaringiz yoki parolingiz o‘zgarsa, sizning seanslaringiz ham bekor qilinadi va qayta kirasiz.
          </Notice>
        )}
        {done && (
          <Notice tone="success" live="auto">
            {done}
          </Notice>
        )}

        <RolePicker roles={roles} value={chosen} onChange={setChosen} legend="Rollar" />
        <div className={styles.actions}>
          <Button
            variant="primary"
            isDisabled={!rolesChanged || nextRoles.length === 0}
            onPress={() => {
              setDone(null)
              setPending({ kind: 'roles', roles: nextRoles })
            }}
          >
            Rollarni saqlash
          </Button>
          {chosen.size === 0 && <span className={styles.muted}>Kamida bitta rol tanlang.</span>}
        </div>

        <div className={styles.actions}>
          {user.is_active ? (
            <Button
              variant="danger"
              isDisabled={self}
              onPress={() => {
                setDone(null)
                setPending({ kind: 'active', active: false })
              }}
            >
              Hisobni o‘chirish
            </Button>
          ) : (
            <Button
              variant="secondary"
              onPress={() => {
                setDone(null)
                setPending({ kind: 'active', active: true })
              }}
            >
              Hisobni qayta yoqish
            </Button>
          )}
        </div>

        <form
          className={styles.inline}
          aria-label="Vaqtinchalik parol"
          onSubmit={(e) => {
            e.preventDefault()
            if (!password) return
            setDone(null)
            setPending({ kind: 'password', password })
          }}
        >
          <TextField
            label="Yangi vaqtinchalik parol"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={setPassword}
            description="Kamida 12 belgi, foydalanuvchi nomisiz. Foydalanuvchi birinchi kirishda uni almashtiradi."
          />
          <Button type="submit" variant="secondary" isDisabled={password.length === 0}>
            Parolni tiklash
          </Button>
        </form>
      </div>

      <ConfirmDialog
        isOpen={pending !== null}
        onOpenChange={(open) => !open && setPending(null)}
        tone={pending?.kind === 'active' && !pending.active ? 'danger' : 'primary'}
        title={
          pending?.kind === 'roles'
            ? `${user.username}: rollarni o‘zgartirasizmi?`
            : pending?.kind === 'password'
              ? `${user.username}: parolni tiklaysizmi?`
              : pending?.kind === 'active' && pending.active
                ? `${user.username}: hisobni qayta yoqasizmi?`
                : `${user.username}: hisobni o‘chirasizmi?`
        }
        details={
          pending?.kind === 'roles' ? (
            <DescriptionList
              layout="stacked"
              items={[
                { id: 'from', term: 'Hozir', description: <RoleBadges codes={user.roles} roles={roles} /> },
                { id: 'to', term: 'Yangi', description: <RoleBadges codes={pending.roles} roles={roles} /> },
              ]}
            />
          ) : undefined
        }
        consequence={consequence}
        confirmLabel={
          pending?.kind === 'roles'
            ? 'Rollarni saqlash'
            : pending?.kind === 'password'
              ? 'Parolni tiklash'
              : pending?.kind === 'active' && pending.active
                ? 'Hisobni yoqish'
                : 'O‘chirish'
        }
        onConfirm={confirm}
      />
    </Section>
    </div>
  )
}

function CreateUserDialog({
  roles,
  isOpen,
  onOpenChange,
  onCreated,
}: {
  roles: readonly Role[]
  isOpen: boolean
  onOpenChange: (open: boolean) => void
  onCreated: (u: AdminUser) => void
}) {
  const create = useCreateUser()
  const [username, setUsername] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [chosen, setChosen] = useState<Set<string>>(() => new Set())

  // Every way out (cancel, Esc, success) clears the form, the temporary password included, and the last error.
  const close = () => {
    if (create.isPending) return
    setUsername('')
    setDisplayName('')
    setEmail('')
    setPassword('')
    setChosen(new Set())
    create.reset()
    onOpenChange(false)
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (create.isPending || chosen.size === 0) return
    create.mutate(
      { username, display_name: displayName, email: email.trim() || null, password, roles: orderedRoles(roles, chosen) },
      {
        onSuccess: (user) => {
          if (user) onCreated(user)
          setUsername('')
          setDisplayName('')
          setEmail('')
          setPassword('')
          setChosen(new Set())
          create.reset()
          onOpenChange(false)
        },
      },
    )
  }

  return (
    <Dialog
      title="Yangi foydalanuvchi"
      size="md"
      isOpen={isOpen}
      onOpenChange={(open) => (open ? onOpenChange(true) : close())}
      isLocked={create.isPending}
      isDismissable={false}
    >
      <form className={styles.stack} aria-label="Yangi foydalanuvchi" onSubmit={submit}>
        <TextField
          label="Foydalanuvchi nomi"
          value={username}
          onChange={setUsername}
          isRequired
          autoComplete="off"
          description="3–64 belgi: lotin harflari, raqamlar, nuqta, chiziqcha, pastki chiziq."
        />
        <TextField label="Ko‘rsatiladigan ism" value={displayName} onChange={setDisplayName} isRequired />
        <TextField label="E-pochta (ixtiyoriy)" type="email" value={email} onChange={setEmail} />
        <TextField
          label="Vaqtinchalik parol"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={setPassword}
          isRequired
          description="Kamida 12 belgi, foydalanuvchi nomisiz. Foydalanuvchi birinchi kirishda uni almashtiradi."
        />
        <RolePicker roles={roles} value={chosen} onChange={setChosen} legend="Rollar (kamida bittasi)" />
        {create.isError && (
          <Notice tone="critical" live="auto" title="Foydalanuvchi yaratilmadi">
            {problemMessage(create.error)}
          </Notice>
        )}
        <div className={styles.actions}>
          <Button variant="secondary" isDisabled={create.isPending} onPress={close}>
            Bekor qilish
          </Button>
          <Button type="submit" variant="primary" isLoading={create.isPending} isDisabled={chosen.size === 0}>
            Foydalanuvchini yaratish
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

export function UsersPanel() {
  const [query, setQuery] = useState('')
  const [q, setQ] = useState('')
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState<AdminUser | null>(null)
  const [creating, setCreating] = useState(false)
  const [created, setCreated] = useState<string | null>(null)
  const usersQ = useUsers(q, offset)
  const rolesQ = useRoles()
  const roles = rolesQ.data?.roles

  const state = queryState(usersQ, 'Foydalanuvchilar', 'admin.users') ?? queryState(rolesQ, 'Rollar', 'admin.users')
  // The list is the source of truth; the editor keeps the last answer only while the user is off this page.
  const current = selected ? (usersQ.data?.items.find((u) => u.id === selected.id) ?? selected) : null

  const columns: TableColumn<AdminUser>[] = [
    {
      id: 'user',
      header: 'Foydalanuvchi',
      isRowHeader: true,
      cell: (u) => (
        <span className={styles.cellStack}>
          <code>{u.username}</code>
          <span>{u.display_name}</span>
        </span>
      ),
    },
    { id: 'roles', header: 'Rollar', cell: (u) => <RoleBadges codes={u.roles} roles={roles} /> },
    { id: 'state', header: 'Holat', cell: (u) => <StateBadges user={u} /> },
    { id: 'login', header: 'Oxirgi kirish', cell: (u) => (u.last_login_at ? formatDateTime(u.last_login_at) : 'Hali kirmagan') },
    {
      id: 'open',
      header: 'Amal',
      cell: (u) => (
        <Button size="sm" variant="secondary" onPress={() => setSelected(u)} aria-label={`${u.username}: boshqarish`}>
          Boshqarish
        </Button>
      ),
    },
  ]

  return (
    <div className={styles.stack}>
      <div className={styles.toolbar}>
        <form
          className={styles.inline}
          role="search"
          aria-label="Foydalanuvchilarni qidirish"
          onSubmit={(e) => {
            e.preventDefault()
            setOffset(0)
            setQ(query.trim())
          }}
        >
          <TextField label="Foydalanuvchi nomi bo‘yicha" value={query} onChange={setQuery} type="search" />
          <Button type="submit" variant="secondary">
            Qidirish
          </Button>
        </form>
        <Button variant="primary" isDisabled={!roles} onPress={() => setCreating(true)}>
          Yangi foydalanuvchi
        </Button>
      </div>
      {created && (
        <Notice tone="success" live="auto">
          {created}
        </Notice>
      )}

      {state ?? (
        <>
          <Table
            caption="Foydalanuvchilar"
            hideCaption
            columns={columns}
            rows={usersQ.data?.items ?? []}
            getRowId={(u) => u.id}
            isRowHighlighted={(u) => u.id === current?.id}
            className={usersQ.isPlaceholderData ? styles.stale : undefined}
            emptyMessage={q ? `“${q}” bo‘yicha foydalanuvchi topilmadi.` : 'Foydalanuvchi yo‘q.'}
          />
          {usersQ.data && usersQ.data.total > USERS_PAGE && (
            <Pagination
              label="Foydalanuvchilar sahifalari"
              hasPrevious={offset > 0}
              hasNext={offset + USERS_PAGE < usersQ.data.total}
              onPrevious={() => setOffset(Math.max(0, offset - USERS_PAGE))}
              onNext={() => setOffset(offset + USERS_PAGE)}
              loading={usersQ.isFetching ? 'next' : undefined}
              summary={`${formatNumber(offset + 1)}–${formatNumber(Math.min(offset + USERS_PAGE, usersQ.data.total))} / ${formatNumber(usersQ.data.total)}`}
            />
          )}
          {current && roles && <UserEditor key={current.id} user={current} roles={roles} onChanged={setSelected} />}
        </>
      )}

      {roles && (
        <CreateUserDialog
          roles={roles}
          isOpen={creating}
          onOpenChange={setCreating}
          onCreated={(u) => {
            setCreated(`${u.username} yaratildi. U birinchi kirishda vaqtinchalik parolni almashtiradi.`)
            setSelected(u)
          }}
        />
      )}
    </div>
  )
}
