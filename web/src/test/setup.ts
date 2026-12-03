/**
 * Global test setup. Testing Library's async utilities (findBy*, waitFor) default to 1 s, which interaction-heavy
 * tests exceed only when the machine is loaded by parallel gates; 5 s changes how long a query may wait, never what
 * it asserts (README decision on gates: slow tests are still listed by the gate).
 */
import { configure } from '@testing-library/react'

configure({ asyncUtilTimeout: 5000 })
