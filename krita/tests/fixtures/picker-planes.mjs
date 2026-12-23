// The planes and areas a colour is picked on: where a colour sits, what is under a point, and the pixels.
import { b64 } from './load.mjs';
import { between, load, out, pick, rand, samples, table, toRgb } from './picker-common.mjs';

const P = await load('src/shared/color/picker.ts');
const V = await load('src/shared/color/value.ts');
const PL = await load('src/shared/color/plane.ts');
const A = await load('src/shared/color/area.ts');

const runs = (d) => {
  const res = [];
  let cur = null;
  for (const m of d.matchAll(/([ML])(-?[\d.]+(?:e-?\d+)?) (-?[\d.]+(?:e-?\d+)?)/g)) {
    if (m[1] === 'M' || !cur) {
      cur = [];
      res.push(cur);
    }
    cur.push([+m[2], +m[3]]);
  }
  return res;
};
const art = (a) => ({ px: b64(a.px), srgb: runs(a.srgb), p3: runs(a.p3), empty: a.empty });

/** the OKLCH planes and their gamut edges */
export function planes() {
  out.planeFixed = table(
    ['id', 'l', 'c', 'h', 'v'],
    samples(1500).map((o) => {
      const id = pick(['lc', 'ch', 'hl']);
      return [id, ...o, PL.planeFixed(id, o)];
    }),
  );
  out.planePoint = table(
    ['id', 'l', 'c', 'h', 'axis', 'u', 'v'],
    samples(1800).map((o) => {
      const id = pick(['lc', 'ch', 'hl']);
      const axis = pick([0.1, 0.15, 0.25, 0.3, 0.35, 0.4]);
      return [id, ...o, axis, ...PL.planePoint(id, o, axis)];
    }),
  );
  out.planeColour = table(
    ['id', 'u', 'v', 'l', 'c', 'h', 'axis', 'l2', 'c2', 'h2'],
    samples(1800).map((o) => {
      const id = pick(['lc', 'ch', 'hl']);
      const axis = pick([0.1, 0.15, 0.25, 0.3, 0.35, 0.4]);
      const u = rand();
      const v = rand();
      return [id, u, v, ...o, axis, ...PL.planeColour(id, u, v, o, axis)];
    }),
  );
  out.planes = [];
  const W = 30;
  const R = 22;
  for (let i = 0; i < 30; i++) {
    const h = i < 4 ? [0, 90, 264, 359.9][i] : Math.round(rand() * 3600) / 10;
    const axis = P.planeAxis(h);
    out.planes.push({
      id: 'lc',
      fixed: h,
      w: W,
      rows: R,
      axis,
      target: null,
      ...art(PL.planeArt('lc', h, W, R, axis, null)),
    });
  }
  for (const l of [0, 0.02, 0.1, 0.25, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.97, 1, 0.33, 0.66])
    out.planes.push({
      id: 'ch',
      fixed: l,
      w: W,
      rows: R,
      axis: 0,
      target: null,
      ...art(PL.planeArt('ch', l, W, R, 0, null)),
    });
  for (const c of [0, 0.01, 0.04, 0.08, 0.12, 0.2, 0.3, 0.37, 0.4, 0.5, 0.15, 0.02])
    out.planes.push({
      id: 'hl',
      fixed: c,
      w: W,
      rows: R,
      axis: 0,
      target: null,
      ...art(PL.planeArt('hl', c, W, R, 0, null)),
    });
  for (const t of [0, 0.003, 0.02, 0.0722, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 0.97, 0.999, 1, 0.2126, 0.7152])
    out.planes.push({
      id: 'ch',
      fixed: 0,
      w: W,
      rows: R,
      axis: 0,
      target: t,
      ...art(PL.planeArt('ch', 0, W, R, 0, t)),
    });
  // a larger grid of each, as the docker draws them
  out.planes.push({
    id: 'lc',
    fixed: 140,
    w: 64,
    rows: 48,
    axis: P.planeAxis(140),
    target: null,
    ...art(PL.planeArt('lc', 140, 64, 48, P.planeAxis(140), null)),
  });
  out.planes.push({
    id: 'ch',
    fixed: 0.62,
    w: 64,
    rows: 48,
    axis: 0,
    target: null,
    ...art(PL.planeArt('ch', 0.62, 64, 48, 0, null)),
  });
  out.planes.push({
    id: 'hl',
    fixed: 0.12,
    w: 64,
    rows: 48,
    axis: 0,
    target: null,
    ...art(PL.planeArt('hl', 0.12, 64, 48, 0, null)),
  });
  out.planes.push({
    id: 'ch',
    fixed: 0,
    w: 64,
    rows: 48,
    axis: 0,
    target: 0.5,
    ...art(PL.planeArt('ch', 0, 64, 48, 0, 0.5)),
  });
  out.gamutEdges = Array.from({ length: 40 }, () => {
    const h = rand() * 360;
    const rows = pick([10, 22, 48]);
    const e = P.gamutEdges(h, rows);
    return { h, rows, srgb: [...e.srgb], p3: [...e.p3] };
  });
  const strips = [];
  for (let i = 0; i < 80; i++) {
    const l = rand();
    const c = pick([0, 0.01, 0.019, 0.05, 0.12, 0.3, rand() * 0.4]);
    const h = rand() * 360;
    const w = pick([40, 64]);
    const ls = PL.lStrip(c, h, w);
    const hs = PL.hStrip(l, c, w);
    strips.push({
      l,
      c,
      h,
      w,
      lpx: b64(ls.px),
      lends: ls.ends,
      lfloor: ls.floor,
      hpx: b64(hs.px),
      hends: hs.ends,
      hfloor: hs.floor,
    });
  }
  out.strips = strips;
  out.contours = [];
  // the value lock's iso lines over the L by C and H by L planes (these live in PickerPlane.tsx: the same maths, written out)
  for (let i = 0; i < 40; i++) {
    const t = between(0.03, 0.97);
    const h = Math.round(rand() * 3600) / 10;
    const axis = P.planeAxis(h);
    const c = pick([0, 0.05, 0.12, 0.25, 0.4]);
    const lcTop = V.holdValue(t, 0.5, h)[1];
    const lc = Array.from({ length: 49 }, (_, k) => {
      const cc = (lcTop * k) / 48;
      return [+((cc / axis) * 100).toFixed(1), +((1 - V.holdValue(t, cc, h)[0]) * 100).toFixed(1)];
    });
    const hl = Array.from({ length: 91 }, (_, k) => [
      +((k / 90) * 64).toFixed(1),
      +((1 - V.holdValue(t, c, k * 4)[0]) * 48).toFixed(1),
    ]);
    out.contours.push({ t, h, axis, c, lc, hl });
  }
}

/** the RGB, HSB and HSL areas */
export function areas() {
  out.rgbAt = table(
    ['r', 'x', 'y', 'r2', 'g', 'b'],
    Array.from({ length: 1500 }, () => {
      const r = Math.round(rand() * 255);
      const x = rand();
      const y = rand();
      return [r, x, y, ...A.rgbAt(r, x, y)];
    }),
  );
  out.rgbPos = table(
    ['r', 'g', 'b', 'x', 'y'],
    Array.from({ length: 1500 }, () => {
      const v = [0, 0, 0].map(() => Math.round(rand() * 255));
      return [...v, ...A.rgbPos(v)];
    }),
  );
  out.hslLine = Array.from({ length: 300 }, () => {
    const t = rand();
    const h = rand() * 360;
    return { t, h, line: A.hslLine(t, h) };
  });
  out.hsbLine = Array.from({ length: 300 }, () => {
    const target = rand();
    const hue = rand() * 360;
    const top = V.hsbHold(target, hue, 100)[0];
    return {
      t: target,
      h: hue,
      line: Array.from({ length: 25 }, (_, i) => [(top * i) / 24, V.hsbHold(target, hue, (top * i) / 24)[1]]),
    };
  });
  out.rgbLine = Array.from({ length: 2000 }, () => {
    const t = rand();
    const r = Math.round(rand() * 255);
    return { t, r, line: A.rgbLine(t, r) };
  });
  out.rgbOnLine = Array.from({ length: 2000 }, () => {
    const t = rand();
    const r = Math.round(rand() * 255);
    const x = between(-0.2, 1.2);
    return { t, r, x, c: A.rgbOnLine(t, r, x) };
  });
  // the area as a grid (the CSS gradients of the Square, drawn from the model's own colours through culori)
  const to8 = (c) => Math.round(Math.min(1, Math.max(0, c)) * 255);
  out.areaGrids = [];
  for (const [kind, ref] of [
    ['hsb', 0],
    ['hsb', 200],
    ['hsb', 300.5],
    ['hsl', 40],
    ['hsl', 359],
    ['rgb', 0],
    ['rgb', 128],
    ['rgb', 255],
  ]) {
    const w = 16;
    const rows = 12;
    const px = new Uint8Array(w * rows * 4);
    for (let y = 0; y < rows; y++)
      for (let x = 0; x < w; x++) {
        const across = (x + 0.5) / w;
        const up = 1 - (y + 0.5) / rows;
        const c =
          kind === 'hsb'
            ? toRgb({ mode: 'hsv', h: ref, s: across, v: up })
            : kind === 'hsl'
              ? toRgb({ mode: 'hsl', h: ref, s: across, l: up })
              : { r: ref / 255, g: up, b: across };
        px.set([to8(c.r), to8(c.g), to8(c.b), 255], (y * w + x) * 4);
      }
    out.areaGrids.push({ kind, ref, w, rows, px: b64(px) });
  }
}
