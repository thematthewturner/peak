import { useLayoutEffect, useRef, type KeyboardEvent, type RefObject } from "react";

const FOCUSABLE = 'button, a[href], input, select, textarea, [tabindex]';

export function useFocusLayer(
  opener: RefObject<HTMLElement | null>,
  fallbackId: string,
  initialFocus: string,
) {
  const ref = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const layer = ref.current;
    if (!layer) return;
    const previous = opener.current;
    (layer.querySelector<HTMLElement>(initialFocus) ?? layer).focus();
    return () => {
      queueMicrotask(() => {
        if (layer.isConnected || (document.activeElement !== document.body && !layer.contains(document.activeElement))) return;
        const target = previous?.isConnected && previous.getClientRects().length
          ? previous
          : document.getElementById(fallbackId);
        target?.focus({ preventScroll: true });
      });
    };
  }, [fallbackId, initialFocus, opener]);

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key !== "Tab" || event.defaultPrevented) return;
    const stops = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(FOCUSABLE))
      .filter(element => element.tabIndex >= 0 && !element.matches(":disabled") && element.getClientRects().length);
    const first = stops.at(0);
    const last = stops.at(-1);
    const active = document.activeElement;
    if (!first || !stops.includes(active as HTMLElement) || active === (event.shiftKey ? first : last)) {
      event.preventDefault();
      ((event.shiftKey ? last : first) ?? ref.current)?.focus();
    }
  }

  return { ref, onKeyDown };
}
