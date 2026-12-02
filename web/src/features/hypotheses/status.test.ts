import { describe, expect, it } from 'vitest'
import { assessmentOf, EVALUATION_STATUS, EVIDENCE_ASSESSMENT, isUnresolved, NO_ASSESSMENT } from './status'

describe('status presentation (decision 17)', () => {
  it('uses red only for a failed evaluation, never for an evidence assessment', () => {
    const red = Object.entries(EVALUATION_STATUS).filter(([, p]) => p.tone === 'critical').map(([k]) => k)
    expect(red).toEqual(['FAILED'])
    expect(Object.values(EVIDENCE_ASSESSMENT).some((p) => p.tone === 'critical')).toBe(false)
  })

  it('keeps untested and unavailable neutral, unresolved amber and supporting green', () => {
    expect(EVALUATION_STATUS.NOT_EVALUATED.tone).toBe('neutral')
    expect(EVALUATION_STATUS.INSUFFICIENT_DATA.tone).toBe('neutral')
    expect(EVALUATION_STATUS.NOT_APPLICABLE.tone).toBe('neutral')
    expect(EVIDENCE_ASSESSMENT.MIXED_EVIDENCE.tone).toBe('warning')
    expect(EVIDENCE_ASSESSMENT.INCONCLUSIVE.tone).toBe('warning')
    expect(EVIDENCE_ASSESSMENT.SUPPORTING_EVIDENCE.tone).toBe('success')
    // Contradicting evidence is an analytical result, not a deviation: neutral, with its own glyph.
    expect(EVIDENCE_ASSESSMENT.CONTRADICTING_EVIDENCE.tone).toBe('neutral')
  })

  it('gives every state its own glyph and words, so colour never carries the meaning alone', () => {
    for (const group of [EVALUATION_STATUS, EVIDENCE_ASSESSMENT]) {
      const all = Object.values(group)
      expect(new Set(all.map((p) => p.icon)).size).toBe(all.length)
      expect(new Set(all.map((p) => p.label)).size).toBe(all.length)
    }
  })

  it('never states a probability or a percentage', () => {
    for (const p of [...Object.values(EVALUATION_STATUS), ...Object.values(EVIDENCE_ASSESSMENT), NO_ASSESSMENT]) {
      expect(`${p.label} ${p.meaning}`).not.toMatch(/%|ehtimol|foiz/i)
    }
  })

  it('shows an assessment only for evaluated hypotheses', () => {
    expect(assessmentOf('INSUFFICIENT_DATA', 'SUPPORTING_EVIDENCE')).toBe(NO_ASSESSMENT)
    expect(assessmentOf('EVALUATED', null)).toBe(NO_ASSESSMENT)
    expect(assessmentOf('EVALUATED', 'MIXED_EVIDENCE')).toBe(EVIDENCE_ASSESSMENT.MIXED_EVIDENCE)
  })

  it('counts missing data and open questions as unresolved, and settled results as resolved', () => {
    expect(isUnresolved('INSUFFICIENT_DATA', null)).toBe(true)
    expect(isUnresolved('NOT_EVALUATED', null)).toBe(true)
    expect(isUnresolved('EVALUATED', 'INCONCLUSIVE')).toBe(true)
    expect(isUnresolved('EVALUATED', 'MIXED_EVIDENCE')).toBe(true)
    expect(isUnresolved('EVALUATED', 'SUPPORTING_EVIDENCE')).toBe(false)
    expect(isUnresolved('NOT_APPLICABLE', null)).toBe(false)
    expect(isUnresolved('FAILED', null)).toBe(false)
  })
})
