// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('../workspace/WorkspaceRoot', () => ({ default: () => <p>ish maydoni</p> }))

// Each test gets the modules afresh: whether the workspace's code is loaded is module state.
async function fresh() {
  vi.resetModules()
  const { preloadWorkspace } = await import('./workspaceLoader')
  const { WorkspaceRootLazy } = await import('./lazyRoots')
  return { preloadWorkspace, WorkspaceRootLazy }
}

afterEach(() => cleanup())

describe('the workspace root', () => {
  it('shows its loading splash while its code loads, then the workspace', async () => {
    const { WorkspaceRootLazy } = await fresh()
    render(<WorkspaceRootLazy />)
    expect(screen.getByRole('status')).toBeTruthy()
    expect(await screen.findByText('ish maydoni')).toBeTruthy()
  })

  it('renders at once, with no splash, once preloaded (the sign-in exit, decision 60)', async () => {
    const { preloadWorkspace, WorkspaceRootLazy } = await fresh()
    await preloadWorkspace()
    render(<WorkspaceRootLazy />)
    expect(screen.queryByRole('status')).toBeNull()
    expect(screen.getByText('ish maydoni')).toBeTruthy()
  })
})
