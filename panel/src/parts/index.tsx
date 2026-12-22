// Every part and tool the panel can show, in the order Panel parts lists them by default (store.ts PART_IDS).
import type { ComponentType } from 'react';
import { AreaPart, HexPart, HoldsPart, NumbersPart, SlidersPart, StylesPart } from './core.tsx';
import { RecentPart, TintsPart } from './swatches.tsx';
import { CheckTool } from '../tools/check.tsx';
import { HarmonyTool } from '../tools/harmony.tsx';
import { LayersTool } from '../tools/layers.tsx';
import { LightTool } from '../tools/light.tsx';
import { MixTool } from '../tools/mix.tsx';
import { PaletteTool } from '../tools/palette.tsx';
import { RampTool } from '../tools/ramp.tsx';
import { VaryTool } from '../tools/vary.tsx';
import type { PartId } from './store.ts';
import type { PartProps } from './types.ts';

export const PARTS: Record<PartId, { label: string; Part: ComponentType<PartProps> }> = {
  styles: { label: 'Style switch', Part: StylesPart },
  area: { label: 'Colour area', Part: AreaPart },
  numbers: { label: 'Number fields', Part: NumbersPart },
  sliders: { label: 'Sliders', Part: SlidersPart },
  holds: { label: 'Hold value and hue', Part: HoldsPart },
  hex: { label: 'Hex, eyedropper, copy', Part: HexPart },
  recent: { label: 'Recent colours', Part: RecentPart },
  tints: { label: 'Tints', Part: TintsPart },
  ramp: { label: 'Ramp', Part: RampTool },
  mix: { label: 'Mix', Part: MixTool },
  harmony: { label: 'Harmony', Part: HarmonyTool },
  light: { label: 'Light', Part: LightTool },
  layers: { label: 'Layers', Part: LayersTool },
  palette: { label: 'Palette', Part: PaletteTool },
  check: { label: 'Check', Part: CheckTool },
  vary: { label: 'Vary', Part: VaryTool },
};
