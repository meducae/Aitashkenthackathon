// @vitest-environment jsdom
import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import '../../design-system/testing/render'
import { actionProps, EvidenceInspectorBlock, HypothesisMatrixBlock, inspectorProps, InvestigationActionBlock, matrixProps } from './blocks'
import { ACTIONS, EVALUATION, GRAPH, MATRIX, request } from './fixtures.test-helpers'

vi.mock('../../charts/Chart', () => ({
  Chart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}))

describe('shared blocks on plain data', () => {
  it('maps the matrix and draws both status dimensions per row, without a probability', () => {
    render(<HypothesisMatrixBlock {...matrixProps(MATRIX)} onSelect={() => {}} />)
    const table = screen.getByRole('region', { name: 'Gipotezalar jadvali' })
    expect(within(table).getAllByRole('columnheader')).toHaveLength(8)
    expect(table.textContent).not.toMatch(/ehtimol|%/)
    expect(within(table).getAllByRole('button').length).toBe(MATRIX.rows.length)
  })

  it('has a compact density for a narrow host, and no row buttons when nothing listens', () => {
    render(<HypothesisMatrixBlock {...matrixProps(MATRIX)} density="compact" filters={false} />)
    const table = screen.getByRole('region', { name: 'Gipotezalar jadvali' })
    expect(within(table).getAllByRole('columnheader').map((h) => h.textContent)).toEqual(['Gipoteza', 'Baholash holati · dalil bahosi', 'Qo‘llab-quvvatlovchi', 'Zid', 'Yetishmaydi'])
    expect(within(table).queryAllByRole('button')).toHaveLength(0)
    expect(screen.queryByRole('radiogroup')).toBeNull()
  })

  it('groups evidence by relationship, marks shared evidence as not independent and hands source rows to the host', () => {
    const open = vi.fn()
    render(<EvidenceInspectorBlock evaluation={inspectorProps(EVALUATION, GRAPH)} onOpenSource={open} headingLevel={2} />)
    const group = screen.getByRole('region', { name: 'Qo‘llab-quvvatlovchi dalillar' })
    expect(within(group).getByText('Mustaqil emas')).toBeTruthy()
    // Without onSelectHypothesis the hypotheses it is shared with are plain text, not buttons.
    expect(within(group).queryByRole('button', { name: 'H02' })).toBeNull()
    fireEvent.click(within(group).getByRole('button', { name: /Manba qatorlari/ }))
    expect(open).toHaveBeenCalledWith('test_dataset', ['o1', 'o2'])
    expect(screen.getByRole('heading', { level: 2 })).toBeTruthy()
  })

  it('says when an evidence item is not in the run’s graph instead of inventing it', () => {
    render(<EvidenceInspectorBlock evaluation={inspectorProps(EVALUATION, null)} />)
    expect(screen.getByText(/bu ishga tushirishning dalil grafigida topilmadi/)).toBeTruthy()
  })

  it('lists requests in rank order and is read-only without onReview', () => {
    const actions = { ...ACTIONS, evidence_requests: [request({ request_id: 'b', priority_rank: 2 }), request({ request_id: 'a', priority_rank: 1 })] }
    const { rerender } = render(<InvestigationActionBlock {...actionProps(actions)} />)
    const list = screen.getByRole('list', { name: 'Dalil so‘rovlari' })
    expect([...list.children].map((li) => li.firstElementChild?.textContent)).toEqual(['Navbat 1', 'Navbat 2'])
    expect(within(list).queryAllByRole('button', { name: 'So‘ralgan' })).toHaveLength(0)
    const review = vi.fn()
    rerender(<InvestigationActionBlock {...actionProps(actions)} onReview={review} />)
    fireEvent.click(within(list.children[0] as HTMLElement).getAllByRole('button', { name: 'So‘ralgan' })[0])
    expect(review).toHaveBeenCalledWith('a', 'requested')
  })
})
