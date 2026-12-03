/**
 * Development-only lab for the mascot: every state at every size, a state switcher, and the live engines' counters.
 * Served by the dev server at /src/features/mascot/lab/index.html; not part of the production build (only index.html is
 * a build input). `?one=lg` mounts a single large mascot, which is how idle CPU is measured (docs/design/MASCOT.md).
 */
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '../../../design-system/fonts.css'
import '../../../design-system/tokens.css'
import { Lab } from './LabPage'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Lab />
  </StrictMode>,
)
