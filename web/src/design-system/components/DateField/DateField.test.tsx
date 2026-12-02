// @vitest-environment jsdom
import { parseDate } from '@internationalized/date';
import { screen } from '@testing-library/react';
import { I18nProvider } from 'react-aria-components';
import { describe, expect, it } from 'vitest';

import { renderWithRouter } from '../../testing/render';
import { DateField } from '.';

/** The visible text of the field's segments, in order. */
function shown(): string {
  const group = screen.getByRole('group');
  return (group.textContent ?? '').replace(/[\u2066-\u2069\u200e\u200f]/g, '');
}

describe('DateField', () => {
  it('shows a slash-separated locale as dd.mm.yyyy', () => {
    renderWithRouter(
      <I18nProvider locale="en-FI">
        <DateField label="Sana" defaultValue={parseDate('2026-12-02')} />
      </I18nProvider>,
    );
    expect(shown()).toBe('02.12.2026');
  });

  it('keeps dots for empty segments too and leaves other locales untouched', () => {
    const { unmount } = renderWithRouter(
      <I18nProvider locale="en-FI">
        <DateField label="Sana" />
      </I18nProvider>,
    );
    expect(shown()).not.toContain('/');
    expect(shown().split('.').length).toBe(3);
    unmount();
    renderWithRouter(
      <I18nProvider locale="en-CA">
        <DateField label="Sana" defaultValue={parseDate('2026-12-02')} />
      </I18nProvider>,
    );
    expect(shown()).toBe('2026-12-02');
  });
});
