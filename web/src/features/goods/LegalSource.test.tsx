// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import '../../design-system/testing/render'
import { DOCUMENTS } from './fixtures.test-helpers'
import { DocumentCard } from './LegalSource'

describe('DocumentCard', () => {
  it('names the act in words, never by its stored kind id', () => {
    render(<DocumentCard doc={{ ...DOCUMENTS[1], doc_type: 'cabinet_resolution' }} />)
    expect(screen.getByText(/· qaror № 716 ·/)).toBeTruthy()
    expect(screen.queryByText(/cabinet_resolution/)).toBeNull()
  })

  it('shows a kind it does not know as stored', () => {
    render(<DocumentCard doc={{ ...DOCUMENTS[0], doc_type: 'Prezident qarori' }} />)
    expect(screen.getByText(/Prezident qarori № PQ-3386/)).toBeTruthy()
  })
})
