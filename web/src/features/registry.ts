/**
 * Area readiness (lead-owned glue). Each area's routes module exports `ready`; navigation shows an area in production
 * only when it is ready, so no placeholder reaches the final navigation. Development builds also list unready areas,
 * marked as under construction, so sessions can reach their screens.
 */
import { ready as admin } from './admin/routes'
import { ready as analyst } from './analyst/routes'
import { ready as cases } from './cases/routes'
import { ready as enterprises } from './enterprises/routes'
import { ready as explanation } from './explanation/routes'
import { ready as fiscal } from './fiscal/routes'
import { ready as goods } from './goods/routes'
import { ready as hypotheses } from './hypotheses/routes'
import { ready as local } from './local/routes'
import { ready as monitoring } from './monitoring/routes'
import { ready as simulator } from './simulator/routes'
import { ready as sources } from './sources/routes'
import { ready as heatmap } from './heatmap/routes'
import { ready as terminal } from './terminal/routes'
import { ready as uzex } from './uzex/routes'

export const AREA_READY: Record<string, boolean> = {
  '/monitoring': monitoring,
  '/grafik': terminal,
  '/issiqlik': heatmap,
  '/uzex': uzex,
  '/tovarlar': goods,
  '/korxonalar': enterprises,
  '/narx-izohi': explanation,
  '/hududlar': local,
  '/simulyator': simulator,
  '/tekshiruvlar': cases,
  // The terminal's Replay mode (directive 11); /tekshiruvlar/:id/gipotezalar is a case sub-route, ready with cases.
  '/qayta-korish': hypotheses,
  '/ai-analyst': analyst,
  '/manbalar': sources,
  '/cheklar': fiscal,
  '/chakana': fiscal,
  '/boshqaruv': admin,
}
