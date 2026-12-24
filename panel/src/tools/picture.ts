import { useEffect, useRef } from 'react';

/**
 * A canvas whose picture takes a while to draw: on the first render and whenever `key` changes, after the page has
 * shown what was pressed or dragged, and once for all the changes that came until then.
 */
export function usePicture(key: string, draw: (ctx: CanvasRenderingContext2D) => void) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const newest = useRef(draw);
  newest.current = draw;
  const waiting = useRef(false);
  useEffect(() => {
    if (waiting.current) return;
    waiting.current = true;
    const paint = () => {
      waiting.current = false;
      const ctx = canvas.current?.getContext('2d', { willReadFrequently: true });
      if (ctx) newest.current(ctx);
    };
    requestAnimationFrame(() => setTimeout(paint));
  }, [key]);
  return canvas;
}
