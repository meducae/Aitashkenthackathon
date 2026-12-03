/**
 * Development-only lab for Mezon (decision 74), served by the dev server at /src/features/mezon/lab/index.html and not
 * part of the production build (only index.html is a build input).
 *   (no query)                      every state at every size through the real <Mezon>, a state switcher, a new
 *                                   selection, the evidence button's count and the live engines' frame counters;
 *   ?still=kutish&px=400[&yaw=-1.57] one still engine on a transparent page, for the posters
 *                                   (scripts/build-mezon-posters.mjs) and the two-angle proof. body[data-ready] once drawn.
 *   ...&at=300[&from=kutish|none]    the same, drawn at the motion's pose 300 ms after the state was set: frame strips.
 */
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '../../../design-system/fonts.css'
import '../../../design-system/tokens.css'
import { MEZON_STATES, type MezonState } from '../motion'
import { Lab, Still } from './LabPage'
import { poseAfter } from './strip'

const params = new URLSearchParams(window.location.search)
const still = params.get('still')
const root = createRoot(document.getElementById('root')!)
if (still && (MEZON_STATES as readonly string[]).includes(still)) {
  document.documentElement.style.background = 'transparent'
  document.body.style.margin = '0'
  document.body.style.background = 'transparent'
  const yaw = params.get('yaw')
  const at = params.get('at')
  const fixedPose = at === null ? undefined : poseAfter(still as MezonState, Number(at), params.get('from') === 'none' ? null : ((params.get('from') as MezonState | null) ?? 'kutish'))
  root.render(<Still state={still as MezonState} px={Number(params.get('px') ?? 400)} yaw={yaw === null ? undefined : Number(yaw)} fixedPose={fixedPose} />)
} else {
  root.render(
    <StrictMode>
      <Lab />
    </StrictMode>,
  )
}
