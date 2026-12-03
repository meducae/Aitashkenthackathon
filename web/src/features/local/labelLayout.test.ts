import { describe, expect, it } from 'vitest'
import { collapsedLabels, type LabelBox } from './labelLayout'

const box = (id: string, left: number, top: number, priority: number, width = 60, height = 40): LabelBox => ({
  id,
  left,
  top,
  right: left + width,
  bottom: top + height,
  priority,
})
const FRAME = { left: 0, top: 0, right: 400, bottom: 300 }

describe('collapsedLabels', () => {
  it('keeps every label when none overlap', () => {
    expect(collapsedLabels([box('a', 0, 0, 1), box('b', 100, 0, 2), box('c', 0, 100, 3)], FRAME, null)).toEqual(new Set())
  })

  it('shrinks the smaller of two overlapping labels', () => {
    expect(collapsedLabels([box('small', 10, 10, 1), box('large', 40, 20, 9)], FRAME, null)).toEqual(new Set(['small']))
  })

  it('always shows the selected label in full, even over a larger district', () => {
    expect(collapsedLabels([box('small', 10, 10, 1), box('large', 40, 20, 9)], FRAME, 'small')).toEqual(new Set(['large']))
  })

  it('treats labels closer than the gap as overlapping, and labels just past it as apart', () => {
    expect(collapsedLabels([box('a', 0, 0, 2), box('b', 61, 0, 1)], FRAME, null)).toEqual(new Set(['b']))
    expect(collapsedLabels([box('a', 0, 0, 2), box('b', 62, 0, 1)], FRAME, null)).toEqual(new Set())
  })

  it('shrinks a label cut by the frame unless it is selected', () => {
    expect(collapsedLabels([box('edge', 370, 10, 5)], FRAME, null)).toEqual(new Set(['edge']))
    expect(collapsedLabels([box('edge', 370, 10, 5)], FRAME, 'edge')).toEqual(new Set())
  })

  it('compares against full labels only: a shrunk label does not push out a third one', () => {
    // b overlaps a (larger) and c; once b is a dot, c no longer collides with anything shown in full.
    const labels = [box('a', 0, 0, 3), box('b', 50, 0, 2), box('c', 100, 0, 1)]
    expect(collapsedLabels(labels, FRAME, null)).toEqual(new Set(['b']))
  })

  it('does not depend on the input order (ties broken by id)', () => {
    const labels = [box('x', 0, 0, 1), box('y', 30, 0, 1), box('z', 300, 200, 1)]
    expect(collapsedLabels(labels, FRAME, null)).toEqual(collapsedLabels([...labels].reverse(), FRAME, null))
    expect(collapsedLabels(labels, FRAME, null)).toEqual(new Set(['y']))
  })
})
