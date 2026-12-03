// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import '../design-system/testing/render'
import WorkspaceNotFound from './WorkspaceNotFound'

const auth = vi.hoisted(() => ({ denied: new Set<string>() }))
vi.mock('../app/auth', () => ({ useAuth: () => ({ can: (p: string) => !auth.denied.has(p) }) }))
afterEach(() => auth.denied.clear())

const renderAt = (path: string) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <WorkspaceNotFound />
    </MemoryRouter>,
  )
const ways = () => screen.queryAllByRole('link').map((a) => [a.textContent, a.getAttribute('href')])

describe('WorkspaceNotFound (directive 14 §8, D1)', () => {
  it('is the page’s single h1, names the address and leads to its section and to the start page', () => {
    renderAt('/uzex/E1/yoq')
    expect(screen.getAllByRole('heading', { level: 1 }).map((h) => h.textContent)).toEqual(['Sahifa topilmadi'])
    expect(screen.getByText('/uzex/E1/yoq')).toBeTruthy()
    expect(ways()).toEqual([
      ['UZEX kuzatuvi', '/uzex'],
      ['Monitoring markazi', '/monitoring'],
    ])
  })

  it('offers only the start page under the start page’s own section', () => {
    renderAt('/monitoring/yoq')
    expect(ways()).toEqual([['Monitoring markazi', '/monitoring']])
  })

  it('never offers a section the user may not open', () => {
    auth.denied.add('cases.read')
    renderAt('/tekshiruvlar/T1/yoq')
    expect(ways()).toEqual([['Monitoring markazi', '/monitoring']])
  })
})
