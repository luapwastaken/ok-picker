// Light's object: the ramp on a sphere, a cube or cloth, in its material's finish, as Design Tools lights it.
import { useEffect, useRef, type PointerEvent } from 'react';
import type { Oklch } from 'dt:shared/color/index.ts';
import type { SurfaceSpec } from 'dt:shared/types.ts';
import { FOLDS, type Fold } from 'dt:renderer/tools/illustration/cloth.ts';
import { FINISH_PRESETS, finishOf, finishPresetOf, SURFACE_SLIDERS } from 'dt:renderer/tools/illustration/finish.ts';
import { lookOf, shade, surface, type Shape } from 'dt:renderer/tools/illustration/shade.ts';
import { makeStore } from '../model/store.ts';
import { rampStore, stepsOf, type RampDef } from '../model/ramp.ts';
import type { PartProps } from '../parts/types.ts';
import { Bar, Btn, fromRgb, Pick, Slide, Switch, useOpen } from './kit.tsx';

type Saved = { shape: Shape; fold: Fold; banded: boolean; surface: SurfaceSpec };
const store = makeStore<Saved>('cspPicker.object', { shape: 'sphere', fold: 'curtain', banded: false, surface: {} });
const SIZE = 240;
const SHAPES: [Shape, string][] = [
  ['sphere', 'Sphere'],
  ['cube', 'Cube'],
  ['cloth', 'Cloth'],
];

export function ObjectView({
  p,
  r,
  azimuth,
  elevation,
}: {
  p: PartProps;
  r: RampDef;
  azimuth: number;
  elevation: number;
}) {
  const s = store.use();
  const canvas = useRef<HTMLCanvasElement>(null);
  const [open, toggle] = useOpen<'surface'>();
  const key = JSON.stringify([r, s, azimuth, elevation]);
  useEffect(() => {
    const ctx = canvas.current!.getContext('2d', { willReadFrequently: true })!;
    const img = ctx.createImageData(SIZE, SIZE);
    shade(
      surface(s.shape, SIZE, s.fold),
      lookOf({
        steps: stepsOf(r).map((x) => x.oklch),
        material: r.material,
        light: r.light,
        surface: s.surface,
        banded: s.banded,
        surround: null,
      }),
      { azimuth, elevation },
      img.data,
    );
    ctx.putImageData(img, 0, 0);
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const down = (e: PointerEvent<HTMLCanvasElement>) => {
    if (e.button !== 0) return;
    const b = e.currentTarget.getBoundingClientRect();
    const [x, y] = [((e.clientX - b.left) / b.width) * SIZE, ((e.clientY - b.top) / b.height) * SIZE].map((v) =>
      Math.min(SIZE - 1, Math.max(0, Math.floor(v))),
    );
    const [red, g, blue, a] = e.currentTarget.getContext('2d')!.getImageData(x, y, 1, 1).data;
    if (a) p.take('ramp', r.base, fromRgb({ r: red, g, b: blue }) as Oklch);
  };
  const finish = finishOf(r.material, s.surface);
  const now = finishPresetOf({ material: r.material, surface: s.surface });
  return (
    <>
      <canvas
        ref={canvas}
        className="ball object"
        width={SIZE}
        height={SIZE}
        role="img"
        aria-label="Lit object"
        onPointerDown={down}
      />
      <Switch label="Shape" value={s.shape} options={SHAPES} onChange={(shape) => store.set({ shape })} />
      {s.shape === 'cloth' && (
        <Switch
          label="Fold"
          value={s.fold}
          options={FOLDS.map((f) => [f.value, f.label] as const)}
          onChange={(fold) => store.set({ fold })}
        />
      )}
      <div className="picks" style={{ ['--in' as string]: 2 }}>
        <Pick
          label="Finish"
          value={now === 'own' ? 'Material’s own' : (FINISH_PRESETS.find((f) => f.id === now)?.label ?? 'Custom')}
          items={() => [
            { label: 'Material’s own', checked: now === 'own', onSelect: () => store.set({ surface: {} }) },
            ...FINISH_PRESETS.map((f) => ({
              label: f.label,
              checked: f.id === now,
              onSelect: () => {
                store.set({ surface: { ...f.surface } });
                if (f.material) rampStore.set({ material: f.material });
              },
            })),
          ]}
        />
        <Pick
          label="Shading"
          value={s.banded ? 'Banded' : 'Smooth'}
          items={() => [
            { label: 'Smooth', checked: !s.banded, onSelect: () => store.set({ banded: false }) },
            { label: 'Banded', checked: s.banded, onSelect: () => store.set({ banded: true }) },
          ]}
        />
      </div>
      <Bar>
        <Btn on={open === 'surface'} onClick={() => toggle('surface')}>
          Surface
        </Btn>
      </Bar>
      {open === 'surface' &&
        SURFACE_SLIDERS.map((x) => (
          <Slide
            key={x.key}
            label={x.label}
            value={Math.round(finish[x.key] * 100)}
            min={0}
            max={100}
            unit="%"
            onChange={(v) => store.set({ surface: { ...s.surface, [x.key]: v / 100 } })}
          />
        ))}
      {open === 'surface' && s.surface.grain !== undefined && (
        <Bar>
          <Btn
            on={!!s.surface.across}
            onClick={() => store.set({ surface: { ...s.surface, across: !s.surface.across } })}
          >
            Grain across
          </Btn>
        </Bar>
      )}
    </>
  );
}
