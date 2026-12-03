// @vitest-environment jsdom
import { act, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { renderWithRouter } from '../../testing/render';
import { createToast, DEFAULT_TOAST_DURATION_MS, enqueueToast } from './toast-queue';
import { ToastProvider, type ToastInput } from '.';
import { useToast } from './useToast';

describe('toast queue', () => {
  it('keeps critical toasts until dismissed, whatever duration was asked for', () => {
    expect(createToast({ tone: 'critical', title: 'x', durationMs: 1000 }, 'a').durationMs).toBeNull();
    expect(createToast({ title: 'x' }, 'b').durationMs).toBe(DEFAULT_TOAST_DURATION_MS);
    expect(createToast({ tone: 'success', title: 'x', durationMs: null }, 'c').durationMs).toBeNull();
  });

  it('drops the oldest routine toast over capacity and never a critical one', () => {
    let list = [createToast({ tone: 'critical', title: 'xato' }, 'c1')];
    for (const id of ['i1', 'i2', 'i3', 'i4']) list = enqueueToast(list, createToast({ title: id }, id), 4);

    expect(list.map((toast) => toast.id)).toEqual(['c1', 'i2', 'i3', 'i4']);
  });
});

function ShowButton({ input }: { input: ToastInput }) {
  const toast = useToast();
  return (
    <button type="button" onClick={() => toast.show(input)}>
      show
    </button>
  );
}

describe('Toaster', () => {
  beforeEach(() => vi.useFakeTimers({ shouldAdvanceTime: true }));
  afterEach(() => vi.useRealTimers());

  it('puts routine toasts in a polite status region and hides them after their duration', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    renderWithRouter(
      <ToastProvider>
        <ShowButton input={{ tone: 'success', title: 'Hisobot tayyor' }} />
      </ToastProvider>,
    );

    await user.click(screen.getByRole('button', { name: 'show' }));
    const status = screen.getByRole('status');
    expect(status.getAttribute('aria-live')).toBe('polite');
    expect(within(status).queryByText('Hisobot tayyor')).not.toBeNull();
    expect(within(status).queryByText('Bajarildi:', { exact: false })).not.toBeNull();

    act(() => vi.advanceTimersByTime(DEFAULT_TOAST_DURATION_MS + 10));
    expect(screen.queryByText('Hisobot tayyor')).toBeNull();
  });

  it('puts critical toasts in an alert region and keeps them until dismissed', async () => {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    renderWithRouter(
      <ToastProvider>
        <ShowButton input={{ tone: 'critical', title: 'Ulanish uzildi' }} />
      </ToastProvider>,
    );

    await user.click(screen.getByRole('button', { name: 'show' }));
    act(() => vi.advanceTimersByTime(DEFAULT_TOAST_DURATION_MS * 3));
    const alert = screen.getByRole('alert');
    expect(within(alert).queryByText('Ulanish uzildi')).not.toBeNull();

    await user.click(within(alert).getByRole('button', { name: 'Bildirishnomani yopish' }));
    expect(screen.queryByText('Ulanish uzildi')).toBeNull();
  });

  it('refuses to work without a provider', () => {
    // React reports the render error before rethrowing it; keep the test output clean.
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    expect(() => renderWithRouter(<ShowButton input={{ title: 'x' }} />)).toThrow(/ToastProvider/);
  });
});
