// @vitest-environment jsdom
import { act, cleanup, render, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { announce, resetAnnouncer } from './announcer';
import { useAnnouncer } from './useAnnouncer';
import { useReducedMotionPreference } from './useReducedMotionPreference';

const region = (politeness: 'polite' | 'assertive') => document.querySelector(`[data-tz-announcer="${politeness}"]`);

afterEach(() => {
  cleanup();
});

describe('announcer', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => {
    vi.useRealTimers();
    resetAnnouncer();
  });

  it('speaks through the region of the requested politeness, then clears it', () => {
    announce('Nusxa olindi');
    announce('Ulanish uzildi', { politeness: 'assertive' });
    vi.advanceTimersByTime(100);

    expect(region('polite')?.textContent).toBe('Nusxa olindi');
    expect(region('assertive')?.textContent).toBe('Ulanish uzildi');
    expect(region('polite')?.getAttribute('aria-live')).toBe('polite');

    vi.advanceTimersByTime(7000);
    expect(region('polite')?.textContent).toBe('');
  });

  it('waits for the delay and can be cancelled before speaking, so fast loads stay silent', () => {
    const loading = announce('Yuklanmoqda', { delayMs: 1000 });
    vi.advanceTimersByTime(600);
    loading.cancel();
    vi.advanceTimersByTime(1000);

    expect(loading.shown).toBe(false);
    expect(region('polite')?.textContent).toBe('');
  });

  it('re-inserts a repeated message so it is spoken again', () => {
    announce('Nusxa olindi');
    vi.advanceTimersByTime(100);
    const first = region('polite')?.firstElementChild;
    announce('Nusxa olindi');
    vi.advanceTimersByTime(100);

    expect(region('polite')?.firstElementChild).not.toBe(first);
  });

  it('drops pending messages of an unmounted component but keeps spoken ones', () => {
    const { result, unmount } = renderHook(() => useAnnouncer());
    act(() => {
      result.current('Tez', { delayMs: 0 });
      result.current('Kechroq', { delayMs: 5000 });
    });
    act(() => vi.advanceTimersByTime(100));
    unmount();
    act(() => vi.advanceTimersByTime(6000));

    expect(region('polite')?.textContent).not.toContain('Kechroq');
  });
});

describe('useReducedMotionPreference', () => {
  let matches = false;
  const listeners = new Set<() => void>();

  beforeEach(() => {
    matches = false;
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => ({
        get matches() {
          return matches;
        },
        addEventListener: (_: string, listener: () => void) => listeners.add(listener),
        removeEventListener: (_: string, listener: () => void) => listeners.delete(listener),
      })),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    listeners.clear();
    delete document.documentElement.dataset.reducedMotion;
  });

  function Probe() {
    return <p>{useReducedMotionPreference() ? 'reduced' : 'full'}</p>;
  }

  it('follows the OS setting and the user setting on <html>', async () => {
    const { container } = render(<Probe />);
    expect(container.textContent).toBe('full');

    act(() => {
      matches = true;
      listeners.forEach((listener) => listener());
    });
    expect(container.textContent).toBe('reduced');

    act(() => {
      matches = false;
      listeners.forEach((listener) => listener());
    });
    expect(container.textContent).toBe('full');

    await act(async () => {
      document.documentElement.dataset.reducedMotion = 'true';
      await Promise.resolve();
    });
    expect(container.textContent).toBe('reduced');
  });
});
