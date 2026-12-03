// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'
import { routes } from './router'

describe('routes', () => {
  it('sends the old public method page to the method in Ma’lumot va metodologiya (decision 50)', () => {
    const method = routes.find((r) => r.path === '/metodologiya')
    expect(method?.element).toMatchObject({ props: { to: '/manbalar?tab=usul', replace: true } })
    // No public page of its own any more: only the design kit stays under the public chrome.
    const publicChildren = routes.find((r) => r.children && r.path === undefined && r.children.some((c) => c.path === '/dizayn'))
    expect(publicChildren?.children?.map((c) => c.path)).toEqual(['/dizayn'])
  })
})
