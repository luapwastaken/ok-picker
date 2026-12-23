// The Layers tool's picture: Design Tools' still life in the drawing's flats, plain, under the layers, or as the ramps say.
import { cssColor } from 'dt:shared/color/index.ts';
import { hexRgb, typedHex, type Rgb } from 'dt:shared/palette/recipe.ts';
import { defaultParts, paintRecipe, paintTargets } from 'dt:renderer/tools/illustration/layers.ts';
import { PART_IDS, stillLifeOf, type PartId } from 'dt:renderer/tools/illustration/still-life.ts';
import type { FlatIn, Row, Solved } from './layers.ts';

export type Show = 'layers' | 'ramps' | 'flats';
export const SIZE = 360;
const NONE = cssColor([0.5, 0, 0]);

export function paintStill(
  ctx: CanvasRenderingContext2D,
  show: Show,
  flats: FlatIn[],
  got: Solved | null,
  rows: Row[],
): void {
  const still = stillLifeOf(SIZE);
  const parts = defaultParts(flats.map((f) => ({ id: f.id, material: f.material })));
  const flat = (p: PartId) => flats.find((f) => f.id === parts[p]);
  still.paint(ctx, (p) => flat(p)?.hex ?? NONE);
  if (show === 'flats' || (show === 'layers' && !got)) return;
  const img = ctx.getImageData(0, 0, still.width, still.height);
  if (show === 'ramps') {
    const rgb = (p: PartId): [Rgb, Rgb, Rgb] | null => {
      const t = flat(p)?.targets;
      return t ? [hexRgb(typedHex(t.shadow)), hexRgb(typedHex(t.light)), hexRgb(typedHex(t.rim))] : null;
    };
    paintTargets(
      still,
      img.data,
      Object.fromEntries(PART_IDS.map((p) => [p, rgb(p)])) as Record<PartId, [Rgb, Rgb, Rgb] | null>,
    );
  } else {
    const r = got!.recipe;
    // the Shadow is clipped to the character, the Cast shadow lands on the background: the two never share a pixel
    const onCast = (p: PartId) => !!r.cast && !!flat(p)?.background && got!.flats.some((f) => f.id === parts[p]);
    const second = r.shadow2 ? PART_IDS.filter((p) => r.shadow2!.clip.includes(parts[p] ?? '')) : null;
    paintRecipe(
      still,
      img.data,
      rows,
      {
        character: still.coverage(PART_IDS.filter((p) => !onCast(p))),
        background: still.coverage(PART_IDS.filter(onCast)),
        second: second && still.coverage(second),
      },
      got!.space,
    );
  }
  ctx.putImageData(img, 0, 0);
}
