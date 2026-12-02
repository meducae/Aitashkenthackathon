// @vitest-environment jsdom
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { renderWithRouter } from '../../testing/render';
import { IconButton } from '../IconButton';
import { Button } from '.';

describe('Button', () => {
  it('presses with mouse and keyboard when enabled', async () => {
    const user = userEvent.setup();
    const onPress = vi.fn();
    renderWithRouter(<Button onPress={onPress}>Hisobotni yuklab olish</Button>);

    await user.click(screen.getByRole('button', { name: 'Hisobotni yuklab olish' }));
    await user.keyboard('{Enter}');

    expect(onPress).toHaveBeenCalledTimes(2);
  });

  it('while loading keeps focus, blocks presses and exposes busy state and progress', async () => {
    const user = userEvent.setup();
    const onPress = vi.fn();
    const { rerender } = renderWithRouter(<Button onPress={onPress}>Hisobotni yuklab olish</Button>);
    const button = screen.getByRole('button', { name: 'Hisobotni yuklab olish' });
    await user.tab();

    rerender(
      <Button onPress={onPress} isLoading iconStart="check">
        Hisobotni yuklab olish
      </Button>,
    );

    expect(document.activeElement).toBe(button);
    expect(button.getAttribute('aria-busy')).toBe('true');
    expect(button.getAttribute('aria-disabled')).toBe('true');
    expect(within(button).queryByRole('progressbar', { name: 'Bajarilmoqda…' })).not.toBeNull();
    await user.click(button);
    await user.keyboard('{Enter}');
    expect(onPress).not.toHaveBeenCalled();
  });

  it('does not submit its form while loading', async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn((event: SubmitEvent) => event.preventDefault());
    renderWithRouter(
      <form onSubmit={(event) => onSubmit(event.nativeEvent as SubmitEvent)}>
        <Button type="submit" isLoading>
          Yuborish
        </Button>
      </form>,
    );

    const button = screen.getByRole('button', { name: 'Yuborish' });
    expect(button.getAttribute('type')).toBe('button');
    await user.click(button);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('is skipped by Tab and ignores presses when disabled', async () => {
    const user = userEvent.setup();
    const onPress = vi.fn();
    renderWithRouter(
      <>
        <Button isDisabled onPress={onPress}>
          Saqlash
        </Button>
        <Button>Ortga</Button>
      </>,
    );

    const disabled = screen.getByRole<HTMLButtonElement>('button', { name: 'Saqlash' });
    expect(disabled.disabled).toBe(true);
    await user.tab();
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Ortga' }));
    await user.click(disabled);
    expect(onPress).not.toHaveBeenCalled();
  });
});

describe('IconButton', () => {
  it('takes its accessible name from the required label and hides the glyph', () => {
    renderWithRouter(<IconButton label="Panelni yopish" icon="close" />);

    const button = screen.getByRole('button', { name: 'Panelni yopish' });
    expect(button.querySelector('svg')?.getAttribute('aria-hidden')).toBe('true');
    expect(button.textContent).not.toMatch(/\S/);
  });

  it('keeps its name while loading and reports progress', () => {
    renderWithRouter(<IconButton label="Nusxa olish" icon="close" isLoading />);

    const button = screen.getByRole('button', { name: /Nusxa olish/ });
    expect(button.getAttribute('aria-busy')).toBe('true');
    expect(within(button).queryByRole('progressbar')).not.toBeNull();
  });
});
