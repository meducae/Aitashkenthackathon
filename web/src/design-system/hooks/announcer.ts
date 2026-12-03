/**
 * Screen-reader announcements through two visually hidden live regions (polite, assertive) appended to
 * document.body on first use, the same approach as React Aria's LiveAnnouncer. Works without a provider.
 * Never announce confidential values (limits, reserves): live regions are read to whoever is listening.
 */

export type Politeness = 'polite' | 'assertive';

export interface AnnounceOptions {
  politeness?: Politeness;
  /** Wait before speaking, e.g. 1000 for "Yuklanmoqda" so fast loads stay silent. */
  delayMs?: number;
}

export interface Announcement {
  /** Cancels a pending message, or removes it from the region if it was already inserted. */
  cancel(): void;
  readonly shown: boolean;
}

/** A region needs to exist briefly before content lands in it, or some screen readers miss the first message. */
const MIN_DELAY_MS = 60;
/** Old text is removed so it is not re-read when someone browses the page later. */
const CLEAR_AFTER_MS = 7000;

const HIDDEN_STYLE: Partial<CSSStyleDeclaration> = {
  position: 'absolute',
  width: '1px',
  height: '1px',
  margin: '-1px',
  padding: '0',
  overflow: 'hidden',
  clip: 'rect(0 0 0 0)',
  clipPath: 'inset(50%)',
  whiteSpace: 'nowrap',
  border: '0',
};

let regions: Record<Politeness, HTMLElement> | null = null;

function createRegion(politeness: Politeness): HTMLElement {
  const region = document.createElement('div');
  region.setAttribute('aria-live', politeness);
  region.setAttribute('aria-atomic', 'true');
  region.dataset.tzAnnouncer = politeness;
  Object.assign(region.style, HIDDEN_STYLE);
  document.body.appendChild(region);
  return region;
}

/** Creates the live regions if they are missing. Safe to call on the server (does nothing). */
export function ensureAnnouncer(): Record<Politeness, HTMLElement> | null {
  if (typeof document === 'undefined') return null;
  if (!regions || !regions.polite.isConnected || !regions.assertive.isConnected) {
    regions?.polite.remove();
    regions?.assertive.remove();
    regions = { polite: createRegion('polite'), assertive: createRegion('assertive') };
  }
  return regions;
}

const NOOP: Announcement = { cancel: () => undefined, shown: false };

export function announce(message: string, { politeness = 'polite', delayMs = 0 }: AnnounceOptions = {}): Announcement {
  const target = ensureAnnouncer();
  if (!target || message.trim() === '') return NOOP;
  const region = target[politeness];
  let node: HTMLElement | null = null;
  let clearTimer: ReturnType<typeof setTimeout> | undefined;
  const showTimer = setTimeout(() => {
    // A fresh node each time makes a repeated identical message speak again.
    node = document.createElement('div');
    node.textContent = message;
    region.replaceChildren(node);
    clearTimer = setTimeout(() => node?.remove(), CLEAR_AFTER_MS);
  }, Math.max(delayMs, MIN_DELAY_MS));

  return {
    cancel() {
      clearTimeout(showTimer);
      clearTimeout(clearTimer);
      node?.remove();
    },
    get shown() {
      return node !== null;
    },
  };
}

/** Removes the regions. For tests. */
export function resetAnnouncer(): void {
  regions?.polite.remove();
  regions?.assertive.remove();
  regions = null;
}
