import { useEffect, useRef, useState } from 'react';

/**
 * Whether the element's content overflows it. An overflowing table wrapper must be reachable by keyboard
 * (tabIndex=0, labelled region) so it can be scrolled (WCAG 2.1.1); a wrapper that fits must not add a tab stop.
 */
export function useScrollableRegion<T extends HTMLElement>() {
  const ref = useRef<T | null>(null);
  const [scrollable, setScrollable] = useState(false);

  useEffect(() => {
    const element = ref.current;
    if (!element || typeof ResizeObserver === 'undefined') return;
    const measure = () =>
      setScrollable(element.scrollWidth > element.clientWidth + 1 || element.scrollHeight > element.clientHeight + 1);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    if (element.firstElementChild) observer.observe(element.firstElementChild);
    return () => observer.disconnect();
  }, []);

  return { ref, scrollable };
}
