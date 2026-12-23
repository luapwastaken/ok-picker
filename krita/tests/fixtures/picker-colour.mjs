// The picker's colour core: conversions, gamut, value, the models, and what stays put while a slider moves.
import { between, load, out, pick, rand, sample, samples, table, toRgb } from './picker-common.mjs';

const C = await load('src/shared/color/index.ts');
const P = await load('src/shared/color/picker.ts');
const V = await load('src/shared/color/value.ts');
const H = await load('src/shared/color/hold.ts');
const F = await load('src/shared/color/fast.ts');
const SPACE = await load('src/shared/palette/space.ts');
const ADJ = await load('src/renderer/tools/design/adjust.ts');

/** oklch to srgb and back, and the most chroma a colour can have */
export function conversions() {
  const rows = [];
  while (rows.length < 1000) {
    const o = [rand(), rand() * 0.4, rand() * 360];
    if (!C.inSrgb(o)) continue;
    const { r, g, b } = toRgb({ mode: 'oklch', l: o[0], c: o[1], h: o[2] });
    rows.push([...o, r, g, b]);
  }
  out.oklchToSrgb = table(['l', 'c', 'h', 'r', 'g', 'b'], rows);
  const fixedRgb = [
    [0, 0, 0],
    [1, 1, 1],
    [0.5, 0.5, 0.5],
    [0.2, 0.2, 0.2],
    [1, 0, 0],
    [0, 1, 0],
    [0, 0, 1],
    [1, 1, 0],
    [0, 1, 1],
    [1, 0, 1],
  ];
  const s2o = [];
  for (let i = 0; i < 1000; i++) {
    const [r, g, b] = i < fixedRgb.length ? fixedRgb[i] : [rand(), rand(), rand()];
    const [l, c, h] = C.toOklch({ mode: 'rgb', r, g, b });
    s2o.push([r, g, b, l, c, h]);
  }
  out.srgbToOklch = table(['r', 'g', 'b', 'l', 'c', 'h'], s2o);
  const mc = [];
  for (let i = 0; i < 1000; i++) {
    const l = rand();
    const h = rand() * 360;
    mc.push([l, h, P.maxChroma(l, h, 'srgb')]);
  }
  out.maxChroma = table(['l', 'h', 'c'], mc);
}

/** what a screen shows of a colour, and whether it can */
export function colourCore() {
  const rows = samples(4000).map((o) => {
    const { r, g, b } = C.displayRgb(o);
    return [...o, r, g, b, C.toHex(o)];
  });
  out.display = table(['l', 'c', 'h', 'r', 'g', 'b', 'hex'], rows);
  out.gamut = table(
    ['l', 'c', 'h', 'srgb', 'p3', 'srgb1e-4', 'srgb1e-3', 'p31e-3'],
    samples(3500).map((o) => [...o, C.inSrgb(o), C.inP3(o), C.inSrgb(o, 1e-4), C.inSrgb(o, 1e-3), C.inP3(o, 1e-3)]),
  );
  const mp = [];
  for (let i = 0; i < 1500; i++) {
    const l = rand();
    const h = rand() * 360;
    mp.push([l, h, P.maxChroma(l, h, 'p3')]);
  }
  out.maxChromaP3 = table(['l', 'h', 'c'], mp);
  out.srgbGamut = table(
    ['l', 'c', 'h', 'l2', 'c2', 'h2', 'fl', 'fc', 'fh'],
    samples(2500).map((o) => [...o, ...C.toSrgbGamut(o), ...SPACE.fitChroma(o)]),
  );
  out.rgb255 = table(
    ['l', 'c', 'h', 'r', 'g', 'b'],
    samples(1500).map((o) => [...o, ...C.rgb255(o)]),
  );
  out.axis = table(
    ['h', 'axis'],
    Array.from({ length: 500 }, () => {
      const h = Math.round(rand() * 3600) / 10;
      return [h, P.planeAxis(h)];
    }),
  );
}

/** the value (greyscale) side */
export function value() {
  out.valueOf = table(
    ['l', 'c', 'h', 'v'],
    samples(3500).map((o) => [...o, V.valueOf(o)]),
  );
  out.greyOf = table(
    ['v', 'hue', 'l', 'c', 'h'],
    Array.from({ length: 800 }, () => {
      const v = between(-0.1, 1.1);
      const hue = rand() * 360;
      return [v, hue, ...V.greyOf(v, hue)];
    }),
  );
  out.pureLuma = table(
    ['h', 'v'],
    [...Array.from({ length: 361 }, (_, i) => i), ...Array.from({ length: 1500 }, () => rand() * 360)].map((h) => [
      h,
      V.pureLuma(h),
    ]),
  );
  const hb = [];
  for (let i = 0; i < 3000; i++) {
    const t = i < 40 ? pick([0, 1, 0.5, 0.2126, 0.7152, 0.0722, 0.001, 0.999, -0.2, 1.3]) : rand();
    const h = rand() * 360;
    const s = pick([0, 100, rand() * 100, rand() * 100]);
    hb.push([t, h, s, ...V.hsbHold(t, h, s)]);
  }
  out.hsbHold = table(['t', 'h', 's', 's2', 'b2'], hb);
  const hl = [];
  for (let i = 0; i < 3000; i++) {
    const t = rand();
    const h = rand() * 360;
    const s = pick([0, 100, rand() * 100, rand() * 100]);
    hl.push([t, h, s, V.hslHold(t, h, s)]);
  }
  out.hslHold = table(['t', 'h', 's', 'l2'], hl);

  // holdValue: sweeps over hue at fixed value and chroma (incl. targets sRGB can't reach at that chroma), then random
  const hv = [];
  for (const t of [0.04, 0.1, 0.2, 0.3, 0.45, 0.6, 0.75, 0.9, 0.97, 0.003, 0.5, 0.0722])
    for (const c of [0, 0.05, 0.15, 0.3, 0.4]) for (let h = 0; h < 360; h += 5) hv.push([t, c, h]);
  for (let i = 0; i < 1800; i++)
    hv.push([
      pick([0, 1, -0.3, 1.4, 0.002, 0.998, rand(), rand(), rand(), rand()]),
      pick([0, rand() * 0.45, rand() * 0.45, -0.1]),
      rand() * 360,
    ]);
  out.holdValue = table(
    ['t', 'c', 'h', 'l2', 'c2', 'h2'],
    hv.map(([t, c, h]) => [t, c, h, ...V.holdValue(t, c, h)]),
  );
  const he = [];
  for (let i = 0; i < 1500; i++) {
    const t = i < 400 ? [0.04, 0.1, 0.3, 0.5, 0.7, 0.9, 0.97, 0.0722][i % 8] : between(0.005, 0.995);
    const h = i < 400 ? (i * 7.3) % 360 : rand() * 360;
    const e = F.heldEdge(t, h);
    he.push([t, h, e.c, e.l]);
  }
  out.heldEdge = table(['t', 'h', 'c', 'l'], he);
}

/** every slider model, there and back */
export function models() {
  const cs = samples(3500);
  out.hsbOf = table(
    ['l', 'c', 'h', 'h2', 's', 'b'],
    cs.map((o) => [...o, ...P.hsbOf(o)]),
  );
  out.hslOf = table(
    ['l', 'c', 'h', 'h2', 's', 'l2'],
    cs.map((o) => [...o, ...P.hslOf(o)]),
  );
  out.rgbOf = table(
    ['l', 'c', 'h', 'r', 'g', 'b'],
    cs.map((o) => [...o, ...C.rgb255(o)]),
  );
  out.cmykOf = table(
    ['l', 'c', 'h', 'c2', 'm', 'y', 'k'],
    cs.map((o) => [...o, ...C.cmykEstimate(o)]),
  );
  const tup = (n, max) =>
    Array.from({ length: n }, () => max.map((m) => pick([0, m, rand() * m, rand() * m, Math.round(rand() * m)])));
  out.fromHsb = table(
    ['h', 's', 'b', 'l', 'c', 'h2'],
    tup(3000, [360, 100, 100]).map((v) => [...v, ...P.fromHsb(v)]),
  );
  out.fromHsl = table(
    ['h', 's', 'l', 'l2', 'c', 'h2'],
    tup(3000, [360, 100, 100]).map((v) => [...v, ...P.fromHsl(v)]),
  );
  out.fromRgb255 = table(
    ['r', 'g', 'b', 'hue', 'l', 'c', 'h'],
    Array.from({ length: 3000 }, () => {
      const g = rand() < 0.3 ? Math.round(rand() * 255) : null;
      const v = g === null ? [Math.round(rand() * 255), Math.round(rand() * 255), Math.round(rand() * 255)] : [g, g, g];
      const hue = rand() * 360;
      return [...v, hue, ...P.fromRgb255(v, hue)];
    }),
  );
  out.fromCmyk = table(
    ['c', 'm', 'y', 'k', 'hue', 'l', 'c2', 'h'],
    Array.from({ length: 2500 }, () => {
      const v = [0, 0, 0, 0].map(() => pick([0, 100, Math.round(rand() * 100), Math.round(rand() * 100)]));
      const hue = rand() * 360;
      return [...v, hue, ...P.fromCmyk(v, hue)];
    }),
  );
  out.hsbHue = table(
    ['ok', 'hsb'],
    [
      0,
      360,
      1e-9,
      ...Array.from({ length: 1500 }, () => rand() * 360),
      ...Array.from({ length: 360 }, (_, i) => i),
    ].map((h) => [h, P.hsbHue(h)]),
  );
  out.keepHue = table(
    ['l', 'c', 'h', 'hue', 'l2', 'c2', 'h2'],
    cs.slice(0, 1500).map((o) => {
      const hue = rand() * 360;
      return [...o, hue, ...P.keepHue(o, hue)];
    }),
  );
  // same colour: pairs that differ by nothing, a hue, a hair or a lot
  const sc = [];
  for (let i = 0; i < 3000; i++) {
    const a = sample();
    const k = rand();
    const b =
      k < 0.25
        ? [...a]
        : k < 0.5
          ? [a[0], a[1], (a[2] + pick([0.2, 0.7, 30, 180])) % 360]
          : k < 0.75
            ? [a[0] + pick([1e-4, 1e-3, 3e-3]), a[1], a[2]]
            : sample();
    sc.push([...a, ...b, P.sameColour(a, b)]);
  }
  out.sameColour = table(['l', 'c', 'h', 'l2', 'c2', 'h2', 'same'], sc);
  out.fromHex = table(
    ['hex', 'hue', 'l', 'c', 'h'],
    Array.from({ length: 1500 }, () => {
      const hex = C.toHex(sample());
      const hue = rand() * 360;
      return [hex, hue, ...P.fromHex(hex, hue)];
    }),
  );
  out.tints = table(
    ['l', 'c', 'h', 'tints'],
    cs.slice(0, 1500).map((o) => [...o, ADJ.tints(o)]),
  );
}

/** the moves that hold a hue or a value */
export function holds() {
  const holdOf = (o) => {
    const h = H.capture(o);
    return rand() < 0.5 ? { ...h, s: rand() * 100, c: rand() * 0.3 } : h;
  };
  const moves = (name, make) => {
    const rows = [];
    while (rows.length < 1600) rows.push(make());
    out[name] = rows;
  };
  const lowGrey = () => rand() < 0.05;
  const tweak = (v, i, x) => v.map((y, j) => (j === i ? x : y));
  const triple = (kind, o) => ({ hsb: P.hsbOf, hsl: P.hslOf })[kind](o);
  for (const [kind, move] of [
    ['hsb', H.hsbMove],
    ['hsl', H.hslMove],
  ]) {
    moves(`${kind}Move`, () => {
      const o = lowGrey() ? [pick([0, 1, 0.002, 0.998]), 0, rand() * 360] : sample();
      const hold = holdOf(o);
      const cur = triple(kind, o);
      const pickNext = pick(['hue', 'sat', 'both', 'third', 'same']);
      let next = cur;
      if (pickNext === 'hue' || pickNext === 'both') next = tweak(next, 0, rand() * 360);
      if (pickNext === 'sat' || pickNext === 'both') next = tweak(next, 1, pick([0, 100, rand() * 100]));
      if (pickNext === 'third') next = tweak(next, 2, rand() * 100);
      const r = move(hold, cur, next);
      return { hold, cur, next, v: r.v, hold2: r.hold };
    });
  }
  moves('oklchMove', () => {
    const o = lowGrey() ? [pick([0, 1, 0.002, 0.998]), 0, rand() * 360] : sample();
    const hold = holdOf(o);
    const pickNext = pick(['hue', 'chroma', 'both', 'light', 'same']);
    let next = [...o];
    if (pickNext === 'hue' || pickNext === 'both') next[2] = rand() * 360;
    if (pickNext === 'chroma' || pickNext === 'both') next[1] = rand() * 0.45;
    if (pickNext === 'light') next[0] = rand();
    const r = H.oklchMove(hold, o, next);
    return { hold, cur: o, next, v: r.v, hold2: r.hold };
  });
  moves('projectMove', () => {
    const o = sample();
    const hold = holdOf(o);
    const made = rand() < 0.5 ? sample() : [o[0], rand() * 0.4, rand() * 360];
    const r = H.projectMove(hold, made);
    return { hold, made, v: r.v, hold2: r.hold };
  });
  out.capture = table(
    ['l', 'c', 'h', 'hold'],
    samples(1500).map((o) => [...o, H.capture(o)]),
  );
  out.resolve = Array.from({ length: 1500 }, () => {
    const value = sample();
    const k = rand();
    const prev =
      k < 0.15
        ? null
        : k < 0.55
          ? H.capture(value)
          : k < 0.7
            ? { ...H.capture(value), last: [value[0], value[1], (value[2] + 0.3) % 360] }
            : H.capture(sample());
    return { prev, value, hold: H.resolve(prev, value) };
  });
  out.canHold = table(
    ['t', 'ok'],
    [0, 1, 0.004, 0.996, 0.003999, 0.996001, ...Array.from({ length: 1000 }, () => rand())].map((t) => [
      t,
      H.canHold(t),
    ]),
  );
}
