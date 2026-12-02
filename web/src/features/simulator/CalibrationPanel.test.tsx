// @vitest-environment jsdom
import { render, screen, within } from '@testing-library/react'
import { beforeAll, describe, expect, it } from 'vitest'
import '../../design-system/testing/render'
import { installLayoutStubs } from '../uzex/testEnv.test-helpers'
import { CalibrationPanel } from './CalibrationPanel'
import { REC } from './fixtures.test-helpers'
import type { ParameterSet } from './types'

beforeAll(() => installLayoutStubs())

// The recorded calibration and parameter set, with the fields session/simulation 9d001e8 adds (activation_refused,
// record.validation with three statuses). Values of the recorded records are unchanged.
const SET_ID = 'set-under-test'
const parameters = {
  ...REC.parameters,
  id: SET_ID,
  parameters: (REC.parameters.parameters as unknown as Record<string, unknown>[]).map((p, i) =>
    i === 0
      ? { ...p, validation: { status: 'passed', z: -0.9 } }
      : i === 1
        ? { ...p, validation: { status: 'validation_insufficient', z: null } }
        : i === 2
          ? { ...p, validation: { status: 'not_tested', reason: 'Boshlang‘ich holat: tekshiruv testi yo‘q' } }
          : p,
  ),
} as unknown as ParameterSet
const calibration = {
  ...REC.calibration,
  results: {
    ...(REC.calibration.results as Record<string, unknown>),
    activated: false,
    activation_refused: { parameters: ['wholesale_change_sd_pct'], reason_uz: 'Tekshiruv uchun ma’lumot yetarli bo‘lmagan baholar bor.' },
  },
}

describe('CalibrationPanel', () => {
  it('shows a refused activation and each parameter’s validation status as the server reports it', () => {
    render(<CalibrationPanel calibration={calibration} parameters={parameters} runParameterSetId={SET_ID} />)
    expect(screen.getByText('Parametrlar to‘plami faollashtirilmadi')).toBeTruthy()
    expect(screen.getByText(/Tekshiruv uchun ma’lumot yetarli bo‘lmagan baholar bor\. \(Ulgurji o‘zgarish hajmi \(SD\), %\)/)).toBeTruthy()
    expect(screen.getByText('faollashtirilmagan')).toBeTruthy()
    const table = screen.getByRole('table', { name: /Parametrlar to‘plami/ })
    expect(within(table).getByText(/O‘tdi \(\|z\| ≤ 2\)/)).toBeTruthy()
    expect(within(table).getByText('Tekshiruv uchun ma’lumot yetarli emas: faollashtirilmaydi')).toBeTruthy()
    expect(within(table).getByText('Tekshiruv belgilanmagan')).toBeTruthy()
    expect(within(table).getByText('Boshlang‘ich holat: tekshiruv testi yo‘q')).toBeTruthy()
  })

  it('says the run used assumptions only when no calibration produced its set', () => {
    render(<CalibrationPanel calibration={null} parameters={undefined} runParameterSetId={null} />)
    expect(screen.getByText('Bu hisob kalibrlanmagan to‘plam bilan hisoblangan')).toBeTruthy()
  })
})
