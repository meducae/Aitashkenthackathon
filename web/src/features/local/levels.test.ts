import { describe, expect, it } from 'vitest'
import { placeLines, resolveLevel } from './levels'

// What the terminal state gives the page: values that parse, and a district's region set from its code.
const level = (place: { region?: string | null; district?: string | null }) => {
  const view = resolveLevel({ region: place.region ?? null, district: place.district ?? null })
  return { region: view.region?.soato ?? null, district: view.district?.soato ?? null, lines: placeLines(view) }
}

const UNKNOWN_REGION = '«1799» kodi hududlar ro‘yxatida yo‘q: respublika ko‘rsatilmoqda.'

describe('the level the terminal state shows', () => {
  it('is the republic without a region or district, a region with `region`, a district inside its own region', () => {
    expect(level({})).toEqual({ region: null, district: null, lines: [] })
    expect(level({ region: '1703' })).toEqual({ region: '1703', district: null, lines: [] })
    expect(level({ region: '1703', district: '1703202' })).toEqual({ region: '1703', district: '1703202', lines: [] })
  })

  it('takes a district’s region from its code when no region is given', () => {
    expect(level({ district: '1726290' })).toEqual({ region: '1726', district: '1726290', lines: [] })
  })

  it('shows the republic for a region code no region has, and says so; a district under it is not shown either', () => {
    expect(level({ region: '1799' })).toEqual({ region: null, district: null, lines: [UNKNOWN_REGION] })
    const lines = [UNKNOWN_REGION, '«1799123» tumani ko‘rsatilmadi: havoladagi hudud topilmadi.']
    expect(level({ region: '1799', district: '1799123' })).toEqual({ region: null, district: null, lines })
    expect(level({ district: '1799123' })).toEqual({ region: null, district: null, lines })
  })

  it('never selects a district outside the region shown, nor an unknown code', () => {
    // The terminal state already drops such a pair; the level keeps the rule on its own.
    expect(level({ region: '1706', district: '1703202' })).toEqual({
      region: '1706',
      district: null,
      lines: ['«1703202» kodi Buxoro viloyati tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.'],
    })
    expect(level({ district: '1726999' })).toEqual({
      region: '1726',
      district: null,
      lines: ['«1726999» kodi Toshkent shahri tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.'],
    })
  })
})
