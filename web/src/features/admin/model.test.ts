import { describe, expect, it } from 'vitest'
import { accountStates, auditQuery, EMPTY_AUDIT_FORM, orderedRoles, sameRoles } from './model'
import { REC, userNamed } from './fixtures.test-helpers'

describe('admin model', () => {
  it('turns inclusive Tashkent days into the server’s since (inclusive) and until (exclusive)', () => {
    expect(auditQuery({ ...EMPTY_AUDIT_FORM, from: '2026-11-30', to: '2026-11-30' })).toEqual({
      since: '2026-11-30T00:00:00+05:00',
      until: '2026-12-01T00:00:00+05:00',
    })
    expect(auditQuery({ ...EMPTY_AUDIT_FORM, to: '2026-12-31' }).until).toBe('2027-01-01T00:00:00+05:00')
    expect(auditQuery({ action: ' iam. ', actor: '', outcome: 'all', from: '', to: '' })).toEqual({ action: 'iam.' })
  })

  it('orders roles as the server’s matrix does and compares them as sets', () => {
    expect(orderedRoles(REC.roles.roles, ['auditor', 'analyst'])).toEqual(['analyst', 'auditor'])
    expect(sameRoles(['investigator', 'analyst'], userNamed('rec-analyst').roles)).toBe(true)
    expect(sameRoles(['analyst'], userNamed('rec-analyst').roles)).toBe(false)
  })

  it('names the account state the server stored', () => {
    const fresh = userNamed('rec-analyst')
    expect(accountStates(fresh, new Date('2026-12-02T12:00:00Z')).map((s) => s.label)).toEqual(['Faol', 'Parolni almashtirishi kerak'])
    const locked = { ...fresh, is_active: false, must_change_password: false, locked_until: '2026-12-02T13:00:00Z' }
    expect(accountStates(locked, new Date('2026-12-02T12:00:00Z')).map((s) => s.label)).toEqual(['O‘chirilgan', 'Vaqtincha bloklangan'])
    expect(accountStates(locked, new Date('2026-12-02T14:00:00Z')).map((s) => s.label)).toEqual(['O‘chirilgan'])
  })
})
