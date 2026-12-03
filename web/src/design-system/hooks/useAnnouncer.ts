import { useCallback, useEffect, useRef } from 'react';

import { announce, ensureAnnouncer, type AnnounceOptions, type Announcement } from './announcer';

export type { AnnounceOptions, Announcement };

/**
 * Returns `announce(message, { politeness, delayMs })` for status messages that must not move focus
 * (WCAG 4.1.3). The live regions are created on mount, ahead of the first message. Messages still waiting
 * for their delay are dropped when the component unmounts; messages already spoken are left alone.
 */
export function useAnnouncer(): (message: string, options?: AnnounceOptions) => Announcement {
  const pending = useRef(new Set<Announcement>());

  useEffect(() => {
    ensureAnnouncer();
    const scheduled = pending.current;
    return () => {
      scheduled.forEach((announcement) => {
        if (!announcement.shown) announcement.cancel();
      });
      scheduled.clear();
    };
  }, []);

  return useCallback((message: string, options?: AnnounceOptions) => {
    const announcement = announce(message, options);
    pending.current.add(announcement);
    return announcement;
  }, []);
}
