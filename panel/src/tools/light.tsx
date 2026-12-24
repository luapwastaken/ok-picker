// Light: what a painter puts on a form of the ramp's colour under its light: seven zones, worked out from four lights.
import { useEffect, useMemo, useRef, type PointerEvent } from 'react';
import { cssColor, rgb255, toHex, type Oklch } from 'dt:shared/color/index.ts';
import { MATERIALS } from 'dt:shared/palette/ramp.ts';
import { DEFAULT_STRENGTHS, GROUND, RANGE, rigOf, ZONES, zonesOf, type ZoneId } from 'dt:shared/palette/zones.ts';

import { BACKDROP, PREVIEW, renderZones, ZONE_TEXT, zoneMap } from 'dt:renderer/tools/illustration/light-zones.ts';
import { presetOf } from 'dt:renderer/tools/illustration/scene.ts';

import { toast } from 'dt:renderer/ui/toast.ts';
import { addRow, colourRow, current } from '../model/palettes.ts';
import { useRamp } from '../model/ramp.ts';
import { makeStore } from '../model/store.ts';
import type { PartProps } from '../parts/types.ts';
import { Bar, Btn, Pick, Slide, sourceItems, Switch } from './kit.tsx';
import { ObjectView } from './object.tsx';
import { LightRow } from './ramp.tsx';

type Saved = {
  strengths: number[] | null;
  rim: Oklch | null;
  ground: Oklch;
  azimuth: number;
  elevation: number;
  view: 'zones' | 'object';
};
const store = makeStore<Saved>('cspPicker.light', {
  strengths: null,
  rim: null,
  ground: [...GROUND],
  azimuth: -45,
  elevation: 45,
  view: 'zones',
});
const NAMES = [
  ['key', 'Key'],
  ['fill', 'Fill'],
  ['bounce', 'Bounce'],
  ['rim', 'Rim'],
] as const;

export function LightTool(p: PartProps) {
  const r = useRamp(p.value);
  const s = store.use();
  const strengths = s.strengths ?? presetOf(r)?.strengths ?? DEFAULT_STRENGTHS;
  const rig = rigOf(r, strengths, { rim: s.rim, ground: s.ground });
  const { zones } = zonesOf(r.base, r.material, rig);
  const pick = (c: Oklch) => p.take('ramp', r.base, c);
  return (
    <div className="tool">
      <Switch
        label="View"
        value={s.view}
        options={[
          ['zones', 'Zones'],
          ['object', 'Object'],
        ]}
        onChange={(view) => store.set({ view })}
      />
      {s.view === 'object' && (
        <>
          <ObjectView p={p} r={r} azimuth={s.azimuth} elevation={s.elevation} />
          <LightRow p={p} r={r} />
        </>
      )}
      {s.view === 'zones' && (
        <>
          <div className="lit">
            <Ball
              zones={zones}
              sharp={MATERIALS.find((m) => m.id === r.material)!.light.sharp}
              sun={{ azimuth: s.azimuth, elevation: Math.max(5, Math.min(85, s.elevation)) }}
              onPick={(z) => pick(zones[z])}
            />
            <div className="zones" role="group" aria-label="Light zones">
              {ZONES.map((z) => (
                <button
                  key={z}
                  type="button"
                  className="zone"
                  aria-pressed={toHex(zones[z]) === toHex(p.value)}
                  onClick={() => pick(zones[z])}
                >
                  <i className="dot" style={{ background: cssColor(zones[z]) }} />
                  {ZONE_TEXT[z].name}
                </button>
              ))}
            </div>
          </div>
          <LightRow p={p} r={r} />
          <div className="picks" style={{ ['--in' as string]: 2 }}>
            <Pick
              label="Rim light"
              colour={s.rim ?? r.light}
              items={() => [
                { label: 'Same as light', checked: !s.rim, onSelect: () => store.set({ rim: null }) },
                'separator',
                ...sourceItems(p, (rim) => store.set({ rim })),
              ]}
            />
            <Pick
              label="Ground"
              colour={s.ground}
              items={() => [
                { label: 'Warm ground', swatch: cssColor(GROUND), onSelect: () => store.set({ ground: [...GROUND] }) },
                'separator',
                ...sourceItems(p, (ground) => store.set({ ground })),
              ]}
            />
          </div>
          {NAMES.map(([id, name], i) => (
            <Slide
              key={id}
              label={name}
              value={Math.round(strengths[i] * 100)}
              min={RANGE[id][0] * 100}
              max={RANGE[id][1] * 100}
              unit="%"
              onChange={(v) => store.set({ strengths: strengths.map((x, k) => (k === i ? v / 100 : x)) })}
            />
          ))}
        </>
      )}
      <Slide
        label="Angle"
        value={s.azimuth}
        min={-180}
        max={180}
        origin={0}
        unit="°"
        onChange={(azimuth) => store.set({ azimuth })}
      />
      <Slide
        label="Height"
        value={s.view === 'zones' ? Math.max(5, Math.min(85, s.elevation)) : s.elevation}
        min={s.view === 'zones' ? 5 : -90}
        max={s.view === 'zones' ? 85 : 90}
        unit="°"
        onChange={(elevation) => store.set({ elevation })}
      />
      {s.view === 'zones' && (
        <Bar>
          <Btn disabled={!s.strengths} onClick={() => store.set({ strengths: null })}>
            Reset strengths
          </Btn>
          <span className="grow" />
          <Btn
            onClick={() => {
              addRow(
                colourRow(
                  ZONES.map((z) => zones[z]),
                  'Light zones',
                  ZONES.map((z) => ZONE_TEXT[z].name),
                ),
              );
              toast.show({ message: `Light zones added to ${current().name}` });
            }}
          >
            Add to palette
          </Btn>
        </Bar>
      )}
    </div>
  );
}

function Ball({
  zones,
  sharp,
  sun,
  onPick,
}: {
  zones: Record<ZoneId, Oklch>;
  sharp: number;
  sun: { azimuth: number; elevation: number };
  onPick(z: ZoneId): void;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  // reading the zones off the ball's normals is the slow part: only the light's direction and the material change it
  const map = useMemo(
    () => zoneMap({ azimuth: sun.azimuth, elevation: sun.elevation }, sharp),
    [sun.azimuth, sun.elevation, sharp],
  );
  const colours = [BACKDROP, ...ZONES.map((z) => zones[z]), zones.light].map((c) => rgb255(c));
  const key = colours.join();
  useEffect(() => {
    const ctx = canvas.current!.getContext('2d')!;
    const img = ctx.createImageData(PREVIEW, PREVIEW);
    renderZones(img.data, map, colours);
    ctx.putImageData(img, 0, 0);
  }, [map, key]); // eslint-disable-line react-hooks/exhaustive-deps
  const down = (e: PointerEvent<HTMLCanvasElement>) => {
    if (e.button !== 0) return;
    const b = e.currentTarget.getBoundingClientRect();
    const at = (v: number, size: number) => Math.min(PREVIEW - 1, Math.max(0, Math.floor((v / size) * PREVIEW)));
    const id = map.px[at(e.clientY - b.top, b.height) * PREVIEW + at(e.clientX - b.left, b.width)];
    if (id >= 1 && id <= ZONES.length) onPick(ZONES[id - 1]);
  };
  return (
    <canvas
      ref={canvas}
      className="ball"
      width={PREVIEW}
      height={PREVIEW}
      role="img"
      aria-label="Lit ball"
      onPointerDown={down}
    />
  );
}
