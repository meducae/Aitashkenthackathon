// @vitest-environment jsdom
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes } from 'react-router';
import { describe, expect, it } from 'vitest';

import { renderWithRouter } from '../../testing/render';
import { Link } from '.';

describe('Link', () => {
  it('navigates inside the app through the router, in the same tab', async () => {
    const user = userEvent.setup();
    renderWithRouter(
      <Routes>
        <Route
          path="/"
          element={
            <Link href="/metodologiya" variant="standalone">
              Metodologiya
            </Link>
          }
        />
        <Route path="/metodologiya" element={<h1>Metodologiya sahifasi</h1>} />
      </Routes>,
    );

    const link = screen.getByRole('link', { name: 'Metodologiya' });
    expect(link.getAttribute('href')).toBe('/metodologiya');
    expect(link.hasAttribute('target')).toBe(false);

    await user.click(link);
    expect(screen.queryByRole('heading', { name: 'Metodologiya sahifasi' })).not.toBeNull();
  });

  it('opens a web address in a new tab without a referrer and says so to screen readers', () => {
    renderWithRouter(<Link href="https://example.com/narxlar">Manba</Link>);

    // dom-accessibility-api trims inline children ("Manba(yangi…"), browsers keep the space, so check the text itself.
    const link = screen.getByRole('link', { name: /^Manba/ });
    expect(link.textContent).toBe('Manba (yangi oynada ochiladi)');
    expect(link.getAttribute('href')).toBe('https://example.com/narxlar');
    expect(link.getAttribute('target')).toBe('_blank');
    expect(link.getAttribute('rel')).toBe('noreferrer');
  });

  it('leaves mailto: and other schemes as plain links in the same tab', () => {
    renderWithRouter(<Link href="mailto:yordam@example.com">Yordam</Link>);

    const link = screen.getByRole('link', { name: 'Yordam' });
    expect(link.getAttribute('href')).toBe('mailto:yordam@example.com');
    expect(link.hasAttribute('target')).toBe(false);
  });
});
