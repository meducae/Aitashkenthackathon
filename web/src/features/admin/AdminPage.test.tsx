// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import AdminPage from './AdminPage'
import { REC, recorded, stubApi, userNamed } from './fixtures.test-helpers'

const permissions = new Set<string>()
let me: { id: string } | null = null
vi.mock('../../app/auth', () => ({ useAuth: () => ({ can: (p: string) => permissions.has(p), user: me }) }))

beforeAll(() => installLayoutStubs())
beforeEach(() => {
  permissions.clear()
  me = { id: userNamed('simweb-admin').id }
})
afterEach(() => vi.unstubAllGlobals())

function renderPage(path = '/boshqaruv') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <AdminPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const ADMIN = ['admin.users', 'admin.audit', 'admin.system']

describe('AdminPage (recorded /admin responses)', () => {
  it('lists only the tabs the user holds a permission for, and refuses a user with none', async () => {
    stubApi()
    permissions.add('admin.audit')
    const { unmount } = renderPage()
    expect(await screen.findByRole('tab', { name: 'Audit jurnali' })).toBeTruthy()
    expect(screen.queryByRole('tab', { name: 'Foydalanuvchilar va rollar' })).toBeNull()
    expect(screen.queryByRole('tab', { name: 'Tizim holati' })).toBeNull()
    unmount()

    permissions.clear()
    renderPage()
    expect(screen.getByText('Boshqaruv: ruxsat yo‘q')).toBeTruthy()
    // the page heading stays, the denial under it
    expect(screen.getByRole('heading', { level: 1, name: 'Boshqaruv' })).toBeTruthy()
  })

  it('changes roles only after a confirmation that says the user’s sessions are revoked', async () => {
    ADMIN.forEach((p) => permissions.add(p))
    let patched = false
    const calls = stubApi((call) => {
      if (call.method === 'PATCH') patched = true
      if (call.method === 'GET' && call.url.pathname.endsWith('/admin/users')) return { body: patched ? REC.usersAfter : REC.users }
      return recorded(call)
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'rec-reviewer: boshqarish' }))
    const editor = await screen.findByRole('region', { name: /\(rec-reviewer\)/ })
    fireEvent.click(within(editor).getByRole('checkbox', { name: /^Auditor/ }))
    fireEvent.click(within(editor).getByRole('button', { name: 'Rollarni saqlash' }))

    const dialog = await screen.findByRole('alertdialog')
    expect(dialog.textContent).toContain('barcha faol seanslari darhol bekor qilinadi')
    expect(calls.some((c) => c.method === 'PATCH')).toBe(false)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Rollarni saqlash' }))

    await waitFor(() => expect(calls.some((c) => c.method === 'PATCH')).toBe(true))
    const patch = calls.find((c) => c.method === 'PATCH')!
    expect(patch.url.pathname).toBe(`/api/v1/admin/users/${userNamed('rec-reviewer').id}`)
    expect(patch.body).toEqual({ roles: ['reviewer', 'auditor'] })
    expect(await screen.findByText('Rollar saqlandi; seanslar bekor qilindi.')).toBeTruthy()
  })

  it('keeps the dialog open with the server’s reason when it refuses a password', async () => {
    ADMIN.forEach((p) => permissions.add(p))
    stubApi((call) => (call.url.pathname.endsWith('/password') ? { status: 422, body: REC.problemWeakPassword } : recorded(call)))
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'rec-reviewer: boshqarish' }))
    const editor = await screen.findByRole('region', { name: /\(rec-reviewer\)/ })
    fireEvent.change(within(editor).getByLabelText('Yangi vaqtinchalik parol'), { target: { value: 'rec-reviewer-123456' } })
    fireEvent.click(within(editor).getByRole('button', { name: 'Parolni tiklash' }))
    const dialog = await screen.findByRole('alertdialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Parolni tiklash' }))
    expect(await within(dialog).findByText(new RegExp(REC.problemWeakPassword.detail))).toBeTruthy()
  })

  it('creates an account with the recorded request, and a cancelled failed attempt leaves nothing behind', async () => {
    ADMIN.forEach((p) => permissions.add(p))
    let refuse = true
    const calls = stubApi((call) =>
      // The server's password-policy answer (recorded on the reset route; create runs the same check_policy).
      call.method === 'POST' && call.url.pathname.endsWith('/admin/users') && refuse
        ? { status: 422, body: REC.problemWeakPassword }
        : recorded(call),
    )
    renderPage()
    const open = async () => {
      const button = await screen.findByRole('button', { name: 'Yangi foydalanuvchi' })
      // Enabled once the role matrix has loaded.
      await waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false))
      fireEvent.click(button)
      return screen.findByRole('form', { name: 'Yangi foydalanuvchi' })
    }
    const fill = (form: HTMLElement) => {
      fireEvent.change(within(form).getByLabelText(/Foydalanuvchi nomi/), { target: { value: REC.userCreated.username } })
      fireEvent.change(within(form).getByLabelText(/Ko‘rsatiladigan ism/), { target: { value: REC.userCreated.display_name } })
      fireEvent.change(within(form).getByLabelText(/Vaqtinchalik parol/), { target: { value: 'test-only-password-1' } })
      fireEvent.click(within(form).getByRole('checkbox', { name: /^Nazoratchi/ }))
    }

    let form = await open()
    fill(form)
    fireEvent.submit(form)
    expect(await within(form).findByText(new RegExp(REC.problemWeakPassword.detail))).toBeTruthy()
    fireEvent.click(within(form).getByRole('button', { name: 'Bekor qilish' }))
    await waitFor(() => expect(screen.queryByRole('form', { name: 'Yangi foydalanuvchi' })).toBeNull())

    form = await open()
    expect(within(form).queryByText(new RegExp(REC.problemWeakPassword.detail))).toBeNull()
    expect((within(form).getByLabelText(/Vaqtinchalik parol/) as HTMLInputElement).value).toBe('')

    refuse = false
    fill(form)
    fireEvent.submit(form)
    expect(await screen.findByText(`${REC.userCreated.username} yaratildi. U birinchi kirishda vaqtinchalik parolni almashtiradi.`)).toBeTruthy()
    const posts = calls.filter((c) => c.method === 'POST' && c.url.pathname.endsWith('/admin/users'))
    expect(posts.at(-1)!.body).toMatchObject({ username: REC.userCreated.username, display_name: REC.userCreated.display_name, email: null, roles: REC.userCreated.roles })
  })

  it('does not offer to deactivate your own account', async () => {
    ADMIN.forEach((p) => permissions.add(p))
    stubApi()
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'simweb-admin: boshqarish' }))
    const editor = await screen.findByRole('region', { name: /\(simweb-admin\)/ })
    expect(within(editor).getByText(/Bu sizning hisobingiz/)).toBeTruthy()
    expect((within(editor).getByRole('button', { name: 'Hisobni o‘chirish' }) as HTMLButtonElement).disabled).toBe(true)
  })

  it('shows the audit chain check as the server answers it, intact or broken', async () => {
    permissions.add('admin.audit')
    let answer: unknown = REC.verify
    stubApi((call) => (call.url.pathname.endsWith('/audit/verify') ? { body: answer } : recorded(call)))
    renderPage()
    const latest = REC.audit.items[0]
    expect(await screen.findAllByText(latest.action)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Zanjirni tekshirish' }))
    expect(await screen.findByText('Zanjir butun')).toBeTruthy()
    expect(screen.getByText(new RegExp(`${REC.verify.checked} ta yozuv tekshirildi`))).toBeTruthy()

    // The shape the server returns for a broken link (audit.service.verify); not recordable on an append-only table.
    answer = { ok: false, checked: 41, broken_at: 42 }
    fireEvent.click(screen.getByRole('button', { name: 'Zanjirni tekshirish' }))
    expect(await screen.findByText('Zanjir uzilgan')).toBeTruthy()
    expect(screen.getByText(/№ 42 yozuvning xeshi/)).toBeTruthy()
  })

  it('names the actor by id when the event has no actor name, and does not invent an actor when the server names none', async () => {
    permissions.add('admin.audit')
    stubApi()
    renderPage()
    const byAdmin = REC.audit.items.find((e) => e.action === 'iam.user_created' && e.actor_id && !e.actor_username)!
    expect((await screen.findAllByText(byAdmin.actor_id!)).length).toBeGreaterThan(0)
    expect(screen.queryByText('tizim')).toBeNull()
  })

  it('filters the audit log on the server', async () => {
    permissions.add('admin.audit')
    const calls = stubApi()
    renderPage()
    await screen.findAllByText(REC.audit.items[0].action)
    fireEvent.change(screen.getByLabelText('Amal (boshlanishi)'), { target: { value: 'iam.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Qo‘llash' }))
    await waitFor(() => expect(calls.some((c) => c.url.searchParams.get('action') === 'iam.')).toBe(true))
  })

  it('shows system status and says the worker heartbeat is not reported', async () => {
    permissions.add('admin.system')
    stubApi()
    renderPage()
    expect(await screen.findByText(REC.system.current_snapshot!)).toBeTruthy()
    expect(screen.getByText(REC.system.version)).toBeTruthy()
    expect(screen.getByText(/yurak urishini \(heartbeat\) bermaydi/)).toBeTruthy()
    expect(await screen.findByText('Navbat bo‘sh.')).toBeTruthy()
  })
})
