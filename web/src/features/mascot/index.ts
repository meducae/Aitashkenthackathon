// Mezon, the AI analyst companion (working name, pending the user's confirmation). Only the light wrapper and the pure
// state logic are exported; three.js loads in the wrapper's lazy chunk. See docs/design/MASCOT.md.
export { Mascot } from './Mascot'
export { MASCOT_SIZE_PX, type MascotSize } from './sizes'
export {
  INITIAL_MACHINE,
  MASCOT_STATES,
  MascotStateMachine,
  STATE_DURATION_MS,
  stateForOutcome,
  transition,
  type MascotEvent,
  type MascotMachine,
  type MascotOutcome,
  type MascotState,
} from './stateMachine'
