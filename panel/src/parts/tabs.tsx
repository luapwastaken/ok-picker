// The tools' tabs, under the picker. The open tab pressed again closes, so the picker can have the whole panel.
import { useEffect, useRef } from 'react';
import { PARTS } from './index.tsx';
import { pressOnce } from '../double-press.ts';
import { pressTab, tabsOf, type Layout } from './store.ts';
import type { PartProps } from './types.ts';

export function Tabs({ layout, p }: { layout: Layout; p: PartProps }) {
  const tabs = tabsOf(layout);
  const open = layout.open && tabs.includes(layout.open) ? layout.open : null;
  const box = useRef<HTMLElement>(null);
  const shown = useRef(open);
  // a tool just opened comes into view: in a low panel it would open below the edge, as if nothing had happened
  useEffect(() => {
    if (open && open !== shown.current) box.current?.scrollIntoView({ block: 'nearest' });
    shown.current = open;
  }, [open]);
  if (!tabs.length) return null;
  const Tool = open && PARTS[open].Part;
  return (
    <section className="toolbox" ref={box}>
      <div
        className="tabs"
        role="tablist"
        aria-label="Tools"
        style={{
          ['--one' as string]: tabs.length,
          ['--two' as string]: tabs.length > 4 ? Math.ceil(tabs.length / 2) : tabs.length,
        }}
      >
        {tabs.map((id) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`tab-${id}`}
            aria-selected={id === open}
            aria-controls="tool"
            onClick={() => {
              pressOnce();
              pressTab(p.layout, id);
            }}
          >
            {PARTS[id].label}
          </button>
        ))}
      </div>
      {Tool && (
        <div role="tabpanel" id="tool" aria-labelledby={`tab-${open}`}>
          <Tool {...p} />
        </div>
      )}
    </section>
  );
}
