import { describe, expect, it } from 'vitest'
import type { Episode } from '../uzex/types'
import { episodeMarker, episodeNote } from './episodeMarkers'

describe('episode markers', () => {
  it('marks an enterprise’s episode as its own dated event, keyed for the terminal state', () => {
    const e = { episode_key: 'E1:2024-01-03', start_date: '2024-01-03', entity_label: 'Korxona E1', cumulative_pct: 3.25 } as Episode
    expect(episodeMarker(e)).toMatchObject({ id: 'episode:E1:2024-01-03', time: '2024-01-03', kind: 'episode' })
    expect(episodeMarker(e).label).toMatch(/^Korxona E1: o‘sish epizodi, R \+3[.,]25%$/)
  })

  it('says why a chart shows no episodes, and never calls them the market’s own', () => {
    expect(episodeNote('not_daily', 0)).toContain('faqat kunlik')
    expect(episodeNote('none', 0)).toContain('kuzatuv hisob-kitobi yo‘q')
    expect(episodeNote('shown', 2)).toContain('bozorning o‘z epizodi emas')
    expect(episodeNote('not_surveilled', 0)).toBeNull()
    expect(episodeNote('loading', 0)).toBeNull()
  })
})
