// @vitest-environment jsdom
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { I18nProvider } from 'react-aria-components';
import { describe, expect, it } from 'vitest';

import { renderWithRouter } from '../../testing/render';
import { ComboBox } from '../ComboBox';
import { NumberField } from '../NumberField';
import { TextField } from '.';

/** Elements referenced by an aria-describedby list, in order. */
function describedBy(element: HTMLElement): HTMLElement[] {
  const ids = element.getAttribute('aria-describedby')?.split(/\s+/).filter(Boolean) ?? [];
  return ids.map((id) => {
    const target = document.getElementById(id);
    if (!target) throw new Error(`aria-describedby points at a missing element #${id}`);
    return target;
  });
}

describe('TextField', () => {
  it('links the description and the error to the input and marks it invalid', () => {
    renderWithRouter(
      <TextField
        label="Yetkazib berish manzili"
        description="Masalan: Samarqand, Urgut tumani"
        errorMessage="Manzilni kiriting"
        isRequired
      />,
    );

    const input = screen.getByRole('textbox', {
      name: 'Yetkazib berish manzili',
      description: 'Masalan: Samarqand, Urgut tumani Manzilni kiriting',
    });
    expect(input.getAttribute('aria-invalid')).toBe('true');
    expect(input.getAttribute('aria-required')).toBe('true');
    expect(describedBy(input).map((node) => node.textContent)).toEqual([
      'Masalan: Samarqand, Urgut tumani',
      'Manzilni kiriting',
    ]);
  });

  it('keeps the required marker visible but out of the accessible name', () => {
    renderWithRouter(<TextField label="Mahsulot" isRequired />);

    expect(screen.getByText('majburiy').getAttribute('aria-hidden')).toBe('true');
    // The name query matches the whole accessible name, so the marker cannot be part of it.
    expect(screen.queryByRole('textbox', { name: 'Mahsulot' })).not.toBeNull();
  });

  it('drops the error and the invalid state once the message is cleared', () => {
    const { rerender } = renderWithRouter(<TextField label="Mahsulot" description="Nomi" errorMessage="Kiriting" />);

    rerender(<TextField label="Mahsulot" description="Nomi" />);

    const input = screen.getByRole('textbox', { name: 'Mahsulot' });
    expect(input.hasAttribute('aria-invalid')).toBe(false);
    expect(describedBy(input).map((node) => node.textContent)).toEqual(['Nomi']);
    expect(screen.queryByText('Kiriting')).toBeNull();
  });

  it('lets an explicit isInvalid override the presence of a message', () => {
    renderWithRouter(<TextField label="Mahsulot" isInvalid />);

    expect(screen.getByRole('textbox', { name: 'Mahsulot' }).getAttribute('aria-invalid')).toBe('true');
  });
});

describe('NumberField', () => {
  it('adds the unit suffix to the accessible name and formats in the locale', async () => {
    const user = userEvent.setup();
    // React Aria's locale for Uzbek pages: browsers often lack Uzbek number data, and Russian uses the same
    // separators (a no-break space between thousands, a decimal comma).
    renderWithRouter(
      <I18nProvider locale="ru-UZ">
        <NumberField label="Miqdor" unit="t" defaultValue={1250.5} formatOptions={{ maximumFractionDigits: 3 }} />
      </I18nProvider>,
    );

    const input = screen.getByRole<HTMLInputElement>('textbox', { name: 'Miqdor, t' });
    expect(input.value).toBe('1 250,5');
    await user.clear(input);
    await user.type(input, '18,5');
    await user.tab();
    expect(input.value).toBe('18,5');
  });
});

describe('ComboBox', () => {
  it('matches options regardless of the apostrophe the person typed', async () => {
    const user = userEvent.setup();
    renderWithRouter(
      <ComboBox
        label="Viloyat"
        options={[
          { id: 'sam', label: 'Samarqand' },
          { id: 'fer', label: 'Fargʻona' },
          { id: 'qash', label: 'Qashqadaryo' },
        ]}
      />,
    );

    await user.type(screen.getByRole('combobox', { name: 'Viloyat' }), "farg'o");

    const listbox = await screen.findByRole('listbox');
    expect(within(listbox).getAllByRole('option').map((option) => option.textContent)).toEqual(['Fargʻona']);
  });
});
