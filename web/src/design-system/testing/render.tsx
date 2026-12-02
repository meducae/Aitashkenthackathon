import { cleanup, render, type RenderOptions, type RenderResult } from '@testing-library/react';
import type { ReactElement } from 'react';
import { MemoryRouter } from 'react-router';
import { afterEach } from 'vitest';

/**
 * Test-only: renders design-system components inside a MemoryRouter, which Link (react-router) needs. Strings come
 * from the static catalog in ../i18n, which throws under test on an unknown key or a missing placeholder value.
 *
 * Importing this module also unmounts everything after each test: Testing Library only registers that cleanup by
 * itself when vitest globals are on, and this project's config leaves them off.
 */
afterEach(() => {
  cleanup();
});

export interface RenderWithRouterOptions extends Omit<RenderOptions, 'wrapper'> {
  /** The URL the router starts at. */
  route?: string;
}

export function renderWithRouter(ui: ReactElement, { route = '/', ...options }: RenderWithRouterOptions = {}): RenderResult {
  return render(ui, {
    wrapper: ({ children }) => <MemoryRouter initialEntries={[route]}>{children}</MemoryRouter>,
    ...options,
  });
}
