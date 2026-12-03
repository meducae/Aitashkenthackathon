import { describe, expect, it } from 'vitest'
import { placeLines, resolveLevel } from './levels'

const none = { region: null, soato: null }
const level = (selection: { region?: string | null; soato?: string | null }, rejected: { region?: string | null; soato?: string | null } = {}) => {
  const view = resolveLevel({ ...none, ...selection }, { ...none, ...rejected })
  return { region: view.region?.soato ?? null, district: view.district?.soato ?? null, lines: placeLines(view) }
}

describe('the level a link shows', () => {
  it('is the republic without a region or district, a region with `viloyat`, a district inside its own region', () => {
    expect(level({})).toEqual({ region: null, district: null, lines: [] })
    expect(level({ region: '1703' })).toEqual({ region: '1703', district: null, lines: [] })
    expect(level({ region: '1703', soato: '1703202' })).toEqual({ region: '1703', district: '1703202', lines: [] })
  })

  it('takes a district’s region from its code when the link names no region (older links from other screens)', () => {
    expect(level({ soato: '1726290' })).toEqual({ region: '1726', district: '1726290', lines: [] })
  })

  it('shows the republic for a region code that is malformed or unknown, and says so', () => {
    expect(level({}, { region: 'andijon' })).toEqual({
      region: null,
      district: null,
      lines: ['Havoladagi «andijon» hudud kodi emas: respublika ko‘rsatilmoqda.'],
    })
    expect(level({ region: '1799' }).lines).toEqual(['«1799» kodi hududlar ro‘yxatida yo‘q: respublika ko‘rsatilmoqda.'])
    // A district under a region that cannot be shown is not shown in another region either.
    expect(level({ soato: '1703202' }, { region: 'andijon' })).toEqual({
      region: null,
      district: null,
      lines: ['Havoladagi «andijon» hudud kodi emas: respublika ko‘rsatilmoqda.', '«1703202» tumani ko‘rsatilmadi: havoladagi hudud topilmadi.'],
    })
  })

  it('never selects a district outside the region shown, nor an unknown or malformed code', () => {
    expect(level({ region: '1706', soato: '1703202' })).toEqual({
      region: '1706',
      district: null,
      lines: ['«1703202» kodi Buxoro viloyati tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.'],
    })
    expect(level({ soato: '1726999' })).toEqual({
      region: '1726',
      district: null,
      lines: ['«1726999» kodi Toshkent shahri tumanlari ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.'],
    })
    expect(level({ soato: '1799123' })).toEqual({
      region: null,
      district: null,
      lines: ['«1799123» kodi tumanlar ro‘yxatida yo‘q: hech qaysi tuman tanlanmagan.'],
    })
    expect(level({ region: '1726' }, { soato: 'yashnobod' })).toEqual({
      region: '1726',
      district: null,
      lines: ['Havoladagi «yashnobod» tuman kodi emas: hech qaysi tuman tanlanmagan.'],
    })
  })
})
