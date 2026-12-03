import { describe, expect, it } from 'vitest'
import { contextFromSearch, contextQuery, contextSearch, openAnalyst, withoutContext } from './context'

describe('analyst context in the URL (directive 11 §17, terminal keys of decision 62)', () => {
  it('reads a view’s selection from the terminal keys, dates under the API names', () => {
    const params = new URLSearchParams('ask=price_movement&product_key=sugar~ee79ebe7&dataset_id=uzex_weekly_quotes&district=1726273&from=2026-10-01&to=2026-11-23&range=3M&tab=chart')
    expect(contextFromSearch(params)).toEqual({
      kind: 'price_movement',
      product_key: 'sugar~ee79ebe7',
      dataset_id: 'uzex_weekly_quotes',
      district: '1726273',
      range: '3M',
      date_from: '2026-10-01',
      date_to: '2026-11-23',
    })
  })

  it('drops what does not parse and never substitutes a value', () => {
    const params = new URLSearchParams('ask=region&region=17&district=1726&range=2W&from=01.10.2026&event=drop:1&entity=a b')
    expect(contextFromSearch(params)).toEqual({ kind: 'region' })
    expect(contextFromSearch(new URLSearchParams('product_key=sugar~ee79ebe7'))).toBeNull() // no ask: no context
    expect(contextFromSearch(new URLSearchParams('ask=chat'))).toBeNull()
  })

  it('builds the link a view mounts and reads it back unchanged', () => {
    const context = { kind: 'increase_episode' as const, entity: 'E1', product_key: 'sugar~ee79ebe7', event: 'episode:k-17', date_from: '2026-11-01' }
    const href = openAnalyst(context)
    expect(href.startsWith('/ai-analyst?ask=increase_episode&')).toBe(true)
    expect(new URLSearchParams(href.split('?')[1]).get('from')).toBe('2026-11-01') // the terminal key
    expect(contextFromSearch(contextSearch(context))).toEqual(context)
  })

  it('dismissing keeps the terminal state and drops only the analyst marker', () => {
    const next = withoutContext(new URLSearchParams('ask=product&product_key=sugar~ee79ebe7&region=1726'))
    expect(next.toString()).toBe('product_key=sugar%7Eee79ebe7&region=1726')
    expect(contextQuery({ kind: 'product', product_key: 'sugar~ee79ebe7', date_to: '2026-11-23' })).toBe('kind=product&product_key=sugar%7Eee79ebe7&date_to=2026-11-23')
  })
})
