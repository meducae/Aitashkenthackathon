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

  it('shows the server’s own validation label and the check’s scale in the target’s unit (516ad0f record shape)', () => {
    // The fields session/simulation 516ad0f stores on record.validation; the numbers are illustrative test inputs.
    const lowPower = {
      ...parameters,
      parameters: (parameters.parameters as unknown as Record<string, unknown>[]).map((p, i) =>
        i === 0
          ? {
              ...p,
              validation: {
                status: 'passed_low_power',
                label_uz: 'tasdiqlandi (kuchsiz test)',
                z: 0.4,
                validation_interval: [-0.012, 0.031],
                detectable_difference: 0.022,
                unit: 'log/oy',
              },
            }
          : p,
      ),
    } as unknown as ParameterSet
    render(<CalibrationPanel calibration={calibration} parameters={lowPower} runParameterSetId={SET_ID} />)
    const table = screen.getByRole('table', { name: /Parametrlar to‘plami/ })
    expect(within(table).getByText(/^tasdiqlandi \(kuchsiz test\) · z 0,40$/)).toBeTruthy()
    expect(within(table).queryByText(/O‘tdi/)).toBeNull()
    expect(within(table).getByText(/tekshiruv oralig‘i −0,012 … 0,031 log\/oy; aniqlanadigan farq 0,022 log\/oy \(maqsad birligida\)/)).toBeTruthy()
  })

  it('shows each value’s origin in this set as the server labels it (61dd2f5 record shape, recorded set unchanged)', () => {
    const recorded = REC.parameters as unknown as ParameterSet
    render(<CalibrationPanel calibration={REC.calibration} parameters={recorded} runParameterSetId={recorded.id} />)
    const table = screen.getByRole('table', { name: /Parametrlar to‘plami/ })
    expect(within(table).getByRole('columnheader', { name: 'Kelib chiqishi' })).toBeTruthy()
    const row = (name: string) => within(table).getByRole('rowheader', { name }).closest('tr') as HTMLElement
    expect(within(row('price_level:shakar')).getByText('shu kalibrlashda qayta baholandi')).toBeTruthy()
    expect(within(row('wholesale_change_prob_daily')).getByText('ro‘yxatning boshlang‘ich qiymati')).toBeTruthy()
  })

  it('says the run used assumptions only when no calibration produced its set', () => {
    render(<CalibrationPanel calibration={null} parameters={undefined} runParameterSetId={null} />)
    expect(screen.getByText('Bu hisob kalibrlanmagan to‘plam bilan hisoblangan')).toBeTruthy()
  })
})
