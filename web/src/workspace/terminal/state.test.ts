import { describe, expect, it } from 'vitest'
import {
  EMPTY_TERMINAL_STATE,
  TERMINAL_KEYS,
  applyPatch,
  isScrub,
  migrateLegacyParams,
  parseTerminalState,
  terminalHref,
  writeTerminalState,
} from './state'

const parse = (q: string) => parseTerminalState(new URLSearchParams(q))

describe('terminal state', () => {
  it('reads every key of the contract and round-trips it', () => {
    const q =
      'product_id=sugar-01&product_key=shakar~0a1b2c3d&region=1726&district=1726266&entity=E-7&owner=O-2&range=3M' +
      '&from=2026-09-01&to=2026-11-30&dataset_id=uzex-2026&price_type=birja&market=exchange&origin=observed' +
      '&chart=baseline&layer=price.change&frame=2026-11-16&event=episode:ep-9&case=C-12&run=R-3'
    const state = parse(q)
    expect(Object.keys(state)).toEqual([...TERMINAL_KEYS])
    expect(state).toMatchObject({ region: '1726', district: '1726266', range: '3M', event: 'episode:ep-9', run: 'R-3' })
    expect(writeTerminalState(state).toString()).toBe(new URLSearchParams(q).toString())
  })

  it('drops a value that does not parse instead of substituting one', () => {
    const state = parse('range=2D&market=crypto&origin=mixed&chart=candles&from=2026-02-30&frame=yesterday&event=case:1&region=17&layer=Bad Layer')
    expect(state).toEqual(EMPTY_TERMINAL_STATE)
  })

  it('makes a district imply its region and drops a district outside the given region', () => {
    expect(parse('district=1726266')).toMatchObject({ district: '1726266', region: '1726' })
    expect(parse('region=1703&district=1726266')).toMatchObject({ district: null, region: '1703' })
  })

  it('drops a reversed explicit period', () => {
    expect(parse('from=2026-11-30&to=2026-09-01')).toMatchObject({ from: null, to: null })
  })

  it('sets the region with a district and clears a district outside a newly chosen region', () => {
    const inTashkent = applyPatch(EMPTY_TERMINAL_STATE, { district: '1726266' })
    expect(inTashkent).toMatchObject({ region: '1726', district: '1726266' })
    expect(applyPatch(inTashkent, { region: '1703' })).toMatchObject({ region: '1703', district: null })
    expect(applyPatch(inTashkent, { region: '1726' })).toMatchObject({ region: '1726', district: '1726266' })
    expect(applyPatch(inTashkent, { district: null })).toMatchObject({ region: '1726', district: null })
  })

  it('rewrites legacy keys to terminal keys and drops them; a terminal key already present wins', () => {
    const out = migrateLegacyParams(new URLSearchParams('viloyat=1726&product=shakar~0a1b2c3d&episode=ep-9&eval=1&tab=csv'))
    expect(out?.toString()).toBe('tab=csv&region=1726&product_key=shakar%7E0a1b2c3d&event=episode%3Aep-9&origin=synthetic')
    expect(migrateLegacyParams(new URLSearchParams('signal_key=s-1&event=episode:ep-2'))?.toString()).toBe('event=episode%3Aep-2')
    expect(migrateLegacyParams(new URLSearchParams('tuman=1726266&mahsulot=un~11223344&dataset=d1'))?.toString()).toBe(
      'district=1726266&product_key=un%7E11223344&dataset_id=d1',
    )
    expect(migrateLegacyParams(new URLSearchParams('region=1726&tab=csv'))).toBeNull()
    // /hududlar's week key is the recorded date of the observation: a replay frame.
    expect(migrateLegacyParams(new URLSearchParams('davr=2026-11-16'))?.toString()).toBe('frame=2026-11-16')
  })

  it('leaves a repeated product (the UZEX matrix’s own multi-select) alone, and drops eval=0', () => {
    expect(migrateLegacyParams(new URLSearchParams('product=a~00000001&product=b~00000002'))).toBeNull()
    expect(migrateLegacyParams(new URLSearchParams('eval=0'))?.toString()).toBe('')
  })

  it('builds links to another view with the terminal state and none of this view’s page-local keys', () => {
    const state = parse('product_key=shakar~0a1b2c3d&region=1726&range=1M')
    expect(terminalHref('/grafik', state)).toBe('/grafik?product_key=shakar%7E0a1b2c3d&region=1726&range=1M')
    expect(terminalHref('/hududlar', state, { district: '1726262', range: null })).toBe(
      '/hududlar?product_key=shakar%7E0a1b2c3d&region=1726&district=1726262',
    )
    expect(terminalHref('/uzex?tab=csv', EMPTY_TERMINAL_STATE)).toBe('/uzex?tab=csv')
    expect(terminalHref('/monitoring', EMPTY_TERMINAL_STATE)).toBe('/monitoring')
  })

  it('parses patch values like URL values: one that does not parse clears its key and never writes a region', () => {
    const inTashkent = applyPatch(EMPTY_TERMINAL_STATE, { district: '1726266' })
    expect(applyPatch(inTashkent, { district: 'abc' })).toMatchObject({ district: null, region: '1726' })
    expect(applyPatch(EMPTY_TERMINAL_STATE, { range: '2D' as never })).toMatchObject({ range: null })
  })

  it('keeps a link’s hash, its repeated keys and its legacy keys (which win over the state)', () => {
    const state = parse('region=1726&product_key=shakar~0a1b2c3d')
    expect(terminalHref('/uzex?product=a~00000001&product=b~00000002#matritsa', state)).toBe(
      '/uzex?product_key=shakar%7E0a1b2c3d&region=1726&product=a%7E00000001&product=b%7E00000002#matritsa',
    )
    expect(terminalHref('/hududlar?viloyat=1703', state)).toBe('/hududlar?product_key=shakar%7E0a1b2c3d&region=1703')
  })

  it('treats a frame-only patch as scrubbing', () => {
    expect(isScrub({ frame: '2026-11-16' })).toBe(true)
    expect(isScrub({ frame: '2026-11-16', region: '1726' })).toBe(false)
    expect(isScrub({})).toBe(false)
  })
})
