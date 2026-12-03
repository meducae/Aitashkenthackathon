import { describe, expect, it } from 'vitest'
import { changeText } from '../ticker/api'
import type { MarketWatchChange } from '../ticker/types'
import { changeLabel } from './model'

const change = (pct: number): MarketWatchChange => ({
  interval: 'previous',
  basis: 'trading_day',
  from_period: '2026-11-30',
  to_period: '2026-12-01',
  comparable: true,
  pct_change: pct,
  entities: 1,
})

describe('changeLabel', () => {
  it('shows a change that rounds to zero as an unsigned 0,00%, on either side of zero', () => {
    expect(changeLabel(change(-0.003))).toBe('0,00%')
    expect(changeLabel(change(0.004))).toBe('0,00%')
    expect(changeLabel(change(0))).toBe('0,00%')
  })

  it('shows any other change exactly as the ticker does', () => {
    expect(changeLabel(change(-1.2))).toBe(changeText(change(-1.2)))
    expect(changeLabel(change(17.57))).toBe(changeText(change(17.57)))
  })
})
