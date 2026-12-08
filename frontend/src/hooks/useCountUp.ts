import { useEffect, useRef, useState } from 'react';

/**
 * Animates a number from its previous value to `target`.
 *
 * Only ever renders values that exist in the data — it interpolates the same
 * number, it never invents one. With `prefers-reduced-motion` it jumps
 * straight to the final value.
 */
export function useCountUp(target: number, duration = 550): number {
  const safeTarget = Number.isFinite(target) ? target : 0;
  const [value, setValue] = useState(0);
  const previous = useRef(0);

  useEffect(() => {
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const from = previous.current;

    if (reduceMotion || from === safeTarget) {
      previous.current = safeTarget;
      setValue(safeTarget);
      return;
    }

    // Integer metrics only; fractional metrics are rendered directly by callers.
    const start = performance.now();
    let frame = 0;

    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - (1 - progress) ** 3;
      setValue(Math.round(from + (safeTarget - from) * eased));
      if (progress < 1) {
        frame = window.requestAnimationFrame(tick);
      } else {
        previous.current = safeTarget;
      }
    };

    frame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frame);
  }, [safeTarget, duration]);

  return value;
}
