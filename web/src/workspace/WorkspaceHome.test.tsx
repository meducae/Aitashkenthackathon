// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import '../design-system/testing/render'
import { homeFor } from './nav'
import { WorkspaceHome } from './WorkspaceHome'

const permissions = new Set<string>()
const can = (p: string) => permissions.has(p)
vi.mock('../app/auth', () => ({ useAuth: () => ({ can }) }))
vi.mock('../features/simulator/SimulationPanel', () => ({
  SimulationPanel: ({ canRun }: { canRun: boolean }) => (
    <section aria-label="Bozor simulyatsiyasi">{canRun ? 'ishga tushirish mumkin' : 'faqat ko‘rish'}</section>
  ),
}))

beforeEach(() => permissions.clear())

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>
}

function renderHome() {
  return render(
    <MemoryRouter initialEntries={['/ish']}>
      <Routes>
        <Route path="/ish" element={<WorkspaceHome />} />
        <Route path="*" element={<Where />} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('WorkspaceHome (/ish)', () => {
  it('shows the observed and the simulated panel side by side, each with its own class', async () => {
    permissions.add('market.read')
    renderHome()
    expect(screen.getByRole('heading', { level: 1, name: 'Bozor holati' })).toBeTruthy()
    const observed = screen.getByRole('region', { name: 'Kuzatilgan bozor' })
    expect(observed.textContent).toContain('Kuzatilgan · ochiq manba')
    expect(observed.textContent).not.toContain('Simulyatsiya')
    expect(screen.getByRole('link', { name: 'Monitoring markazini ochish' }).getAttribute('href')).toBe('/monitoring')
    expect((await screen.findByRole('region', { name: 'Bozor simulyatsiyasi' })).textContent).toBe('faqat ko‘rish')
  })

  it('lets a user with simulation.run start runs from the panel', async () => {
    permissions.add('market.read')
    permissions.add('simulation.run')
    renderHome()
    expect((await screen.findByRole('region', { name: 'Bozor simulyatsiyasi' })).textContent).toBe('ishga tushirish mumkin')
  })

  it('sends a user who may read neither panel to their first area, as before', () => {
    permissions.add('cases.read')
    renderHome()
    expect(screen.getByTestId('where').textContent).toBe(homeFor(can))
    expect(screen.queryByRole('region', { name: 'Bozor simulyatsiyasi' })).toBeNull()
  })
})
