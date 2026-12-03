import { describe, expect, it } from 'vitest'
import type { AnalyticResult, ReceiptLinkOut } from './api'
import {
  cell,
  checkDraft,
  emptyDraft,
  emptyLine,
  linesTotal,
  money,
  normalizeAmount,
  normalizeQuantity,
  officialReceiptUrl,
  STATE_ORDER,
  stateRole,
  tableOf,
  tashkentTime,
  toRequest,
  type Draft,
} from './model'

const LINK: ReceiptLinkOut = {
  url: 'https://ofd.soliq.uz/check?t=TESTFM0000000009&r=901&c=20261130183000&s=900000000901',
  kind: 'check',
  terminal_id: 'TESTFM0000000009',
  receipt_number: '901',
  issued_raw: '20261130183000',
  issued_at: '2026-11-30T13:30:00Z',
  fiscal_sign: '900000000901',
  existing_receipt_id: null,
}

function draft(over: Partial<Draft> = {}): Draft {
  return {
    ...emptyDraft(),
    merchant_tin: '300000009',
    seller_kind: 'legal_entity',
    total_amount: '29 000',
    cash_amount: '29000',
    attested: true,
    lines: [
      { ...emptyLine(1), product_name: 'TEST shakar', mxik_code: '10000000000000009', quantity: '1', unit: 'kg', line_amount: '14500', product_id: 'sugar', confirmed: true },
      { ...emptyLine(2), product_name: 'TEST non', line_amount: '14500,00', confirmed: true },
    ],
    ...over,
  }
}

describe('amounts', () => {
  it('normalizes exact amounts and quantities without floats', () => {
    expect(normalizeAmount('14 500,5')).toBe('14500.50')
    expect(normalizeAmount('0')).toBe('0.00')
    expect(normalizeAmount('12.345')).toBeNull()
    expect(normalizeAmount('-5')).toBeNull()
    expect(normalizeAmount('abc')).toBeNull()
    expect(normalizeQuantity('1,5')).toBe('1.500')
    expect(normalizeQuantity('0')).toBeNull()
    expect(normalizeQuantity('0.0001')).toBeNull()
  })

  it('adds line amounts exactly', () => {
    expect(linesTotal(draft().lines)).toBe('29000.00')
    expect(linesTotal([{ ...emptyLine(1), line_amount: '0.10' }, { ...emptyLine(2), line_amount: '0.20' }])).toBe('0.30')
    expect(linesTotal([{ ...emptyLine(1), line_amount: '' }])).toBeNull()
  })

  it('reads a Tashkent wall-clock time and refuses impossible ones', () => {
    expect(tashkentTime('2026-11-30 18:30')).toBe('2026-11-30T18:30:00+05:00')
    expect(tashkentTime('2026-02-30 10:00')).toBeNull()
    expect(tashkentTime('30.11.2026 18:30')).toBeNull()
  })
})

describe('officialReceiptUrl', () => {
  it('passes only official receipt pages', () => {
    expect(officialReceiptUrl(LINK.url)).toBe(LINK.url)
    expect(officialReceiptUrl('javascript:alert(1)')).toBeNull()
    expect(officialReceiptUrl('https://ofd.soliq.uz.example.com/check')).toBeNull()
    expect(officialReceiptUrl('http://ofd.soliq.uz/check')).toBeNull()
    expect(officialReceiptUrl(42)).toBeNull()
  })
})

describe('checkDraft', () => {
  it('accepts a complete, confirmed and attested transcription', () => {
    expect(checkDraft(draft(), LINK)).toEqual({ problems: [], warnings: [] })
  })

  it('blocks unconfirmed lines, a missing attestation and a bad TIN', () => {
    const lines = draft().lines.map((l, i) => (i === 1 ? { ...l, confirmed: false } : l))
    const { problems } = checkDraft(draft({ lines, attested: false, merchant_tin: '12345' }), LINK)
    expect(problems).toContain('2-satr: rasmiy sahifa bilan solishtirib tasdiqlang.')
    expect(problems).toContain('Rasmiy chek sahifasini ochib solishtirganingizni tasdiqlang.')
    expect(problems).toContain('Sotuvchi STIR: 9 yoki 14 raqam.')
  })

  it('asks for the sign and time only when the link has none', () => {
    const bare = { ...LINK, fiscal_sign: null, issued_at: null }
    const { problems } = checkDraft(draft(), bare)
    expect(problems.some((p) => p.includes('fiskal belgi'))).toBe(true)
    expect(problems.some((p) => p.includes('YYYY-MM-DD HH:MM'))).toBe(true)
    expect(checkDraft(draft({ fiscal_sign: '900000000901', purchased_at: '2026-11-30 18:30' }), bare).problems).toEqual([])
  })

  it('warns, without blocking, when the lines or payments differ from the receipt totals (FV04, FV05)', () => {
    const { problems, warnings } = checkDraft(draft({ total_amount: '30000', cash_amount: '29000' }), LINK)
    expect(problems).toEqual([])
    expect(warnings.some((w) => w.includes('FV04'))).toBe(true)
    expect(warnings.some((w) => w.includes('FV05'))).toBe(true)
    const discounted = draft({ discount_amount: '1000', cash_amount: '28000' })
    expect(checkDraft(discounted, LINK).warnings).toEqual([])
  })
})

describe('toRequest', () => {
  it('sends exact decimals, the link evidence and only confirmed lines', () => {
    const body = toRequest(draft({ branch_code: ' D1 ' }), LINK)
    expect(body).toMatchObject({
      url: LINK.url,
      fiscal_sign: null,
      purchased_at: null,
      receipt_kind: 'sale',
      merchant_tin: '300000009',
      branch_code: 'D1',
      total_amount: '29000.00',
      discount_amount: '0.00',
      cash_amount: '29000.00',
      card_amount: null,
      attested: true,
      entry_method: 'manual',
    })
    expect(body.lines).toEqual([
      { line_no: 1, product_name: 'TEST shakar', mxik_code: '10000000000000009', quantity: '1.000', unit: 'kg', line_amount: '14500.00', line_discount: '0.00', product_id: 'sugar', confirmed: true },
      { line_no: 2, product_name: 'TEST non', mxik_code: null, quantity: '1.000', unit: 'dona', line_amount: '14500.00', line_discount: '0.00', product_id: null, confirmed: true },
    ])
  })
})

describe('result helpers', () => {
  const result = {
    tables: [
      {
        name: 'by_state',
        title_uz: 'Holatlar',
        columns: [
          { name: 'state', type: 'string', role: 'dimension', label_uz: 'Holat' },
          { name: 'receipts', type: 'integer', role: 'measure', label_uz: 'Cheklar' },
        ],
        rows: [['quarantined', 1]],
        row_count: 1,
      },
    ],
  } as unknown as AnalyticResult

  it('finds a table by name and a value by column name, and nothing for absent ones', () => {
    const table = tableOf(result, 'by_state')
    expect(table?.title_uz).toBe('Holatlar')
    expect(tableOf(result, 'by_rule')).toBeNull()
    expect(tableOf(undefined, 'by_state')).toBeNull()
    const row = table!.rows[0] as unknown[]
    expect(cell(table!, row, 'receipts')).toBe(1)
    expect(cell(table!, row, 'lines')).toBeUndefined()
  })

  it('formats so‘m amounts from decimal strings and shows a dash for a missing one', () => {
    expect(money(null)).toBe('—')
    expect(money(undefined)).toBe('—')
    expect(money('14500.00')).toMatch(/^14\D?500,00 so‘m$/)
  })
})

describe('stateRole', () => {
  it('takes eligibility from the server and marks only quarantine and rejection', () => {
    expect(stateRole('rejected', false)).toBe('critical')
    expect(stateRole('quarantined', false)).toBe('caution')
    expect(stateRole('accepted_with_limitations', true)).toBe('eligible')
    expect(stateRole('pending_verification', false)).toBe('muted')
    expect(stateRole('unknown_future_state', true)).toBe('eligible')
  })

  it('orders states with the eligible ones first', () => {
    expect(STATE_ORDER.slice(0, 3)).toEqual(['verified', 'accepted', 'accepted_with_limitations'])
    expect(STATE_ORDER.at(-1)).toBe('rejected')
  })
})
