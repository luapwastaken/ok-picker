// What the panel shows: three layouts (Full and Compact floating, and Docked), each a list of parts in order. A picker
// part is on or off; a tool is a tab under the picker, or pinned among the parts so it is always open. Plus the slider
// sets and the grey check. Kept in the web view's localStorage.
import type { PickerModel } from 'dt:shared/types.ts';
import { makeStore } from '../model/store.ts';

export const TOOL_IDS = ['ramp', 'mix', 'harmony', 'light', 'layers', 'palette', 'check', 'vary'] as const;
export const PART_IDS = [
  'styles',
  'area',
  'numbers',
  'sliders',
  'holds',
  'hex',
  'recent',
  'tints',
  ...TOOL_IDS,
] as const;
export type ToolId = (typeof TOOL_IDS)[number];
export type PartId = (typeof PART_IDS)[number];
export type LayoutId = 'full' | 'compact' | 'docked';
/** `on`: the parts shown, and the tools pinned; `tabs`: the tools behind tabs; `open`: the open tab */
export type Layout = { order: PartId[]; on: PartId[]; tabs: ToolId[]; open: ToolId | null };
export type Preset = 'full' | 'compact' | 'minimal';

export const PRESETS: Record<Preset, { on: PartId[]; tabs: ToolId[] }> = {
  full: { on: ['styles', 'area', 'numbers', 'holds', 'hex', 'recent'], tabs: [...TOOL_IDS] },
  compact: { on: ['area', 'holds', 'hex', 'recent'], tabs: [...TOOL_IDS] },
  minimal: { on: ['area'], tabs: [] },
};
export const isTool = (id: PartId): id is ToolId => (TOOL_IDS as readonly string[]).includes(id);

type State = Record<LayoutId, Layout> & { sliderSets: PickerModel[]; grey: boolean };
const MODELS: PickerModel[] = ['hsb', 'rgb', 'hsl', 'oklch', 'cmyk'];
/** 1.x's names for the tools */
const WAS: Record<string, PartId> = { harmonies: 'harmony', gradient: 'ramp', kept: 'palette' };

const fresh = (p: Preset): Layout => ({
  order: [...PART_IDS],
  on: [...PRESETS[p].on],
  tabs: [...PRESETS[p].tabs],
  open: p === 'full' ? 'ramp' : null,
});
const valid = (ids: unknown): PartId[] =>
  Array.isArray(ids)
    ? [...new Set(ids.map((x) => WAS[x] ?? x))].filter((x): x is PartId => PART_IDS.includes(x as PartId))
    : [];
function layout(saved: Partial<Layout> | undefined, p: Preset): Layout {
  if (!saved) return fresh(p);
  const order = valid(saved.order);
  for (const id of PART_IDS) if (!order.includes(id)) order.push(id); // a part added in a later version goes last
  const on = valid(saved.on);
  // a layout from before there were tabs gets every tool it has not already got
  const tabs = (saved.tabs ? valid(saved.tabs).filter(isTool) : [...TOOL_IDS]).filter((id) => !on.includes(id));
  return { order, on, tabs, open: tabs.includes(saved.open as ToolId) ? saved.open! : null };
}
function clean(s: Partial<State>): State {
  const sets = Array.isArray(s.sliderSets) ? s.sliderSets.filter((m) => MODELS.includes(m)) : [];
  return {
    full: layout(s.full, 'full'),
    compact: layout(s.compact, 'compact'),
    docked: layout(s.docked, 'compact'),
    sliderSets: sets.length ? sets : ['oklch'],
    grey: s.grey === true,
  };
}
const store = makeStore<State>('cspPicker.parts', clean({}), clean);
export const useParts = store.use;

const change = (l: LayoutId, patch: Partial<Layout>) => store.set({ [l]: { ...store.get()[l], ...patch } });

export const togglePart = (l: LayoutId, id: PartId): void => {
  const { on } = store.get()[l];
  change(l, { on: on.includes(id) ? on.filter((x) => x !== id) : [...on, id] });
};
export type Place = 'off' | 'tab' | 'pinned';
export const placeOf = (l: Layout, id: ToolId): Place =>
  l.on.includes(id) ? 'pinned' : l.tabs.includes(id) ? 'tab' : 'off';
export const placeTool = (l: LayoutId, id: ToolId, to: Place): void => {
  const x = store.get()[l];
  change(l, {
    on: to === 'pinned' ? [...x.on.filter((y) => y !== id), id] : x.on.filter((y) => y !== id),
    tabs: to === 'tab' ? [...x.tabs.filter((y) => y !== id), id] : x.tabs.filter((y) => y !== id),
    open: x.open === id && to !== 'tab' ? null : x.open,
  });
};
/** the tab's tool opens; the open one closes */
export const pressTab = (l: LayoutId, id: ToolId): void => change(l, { open: store.get()[l].open === id ? null : id });
/** a tool another one sends the person to: its tab opens (it gets one if it was off) */
export const openTool = (l: LayoutId, id: ToolId): void => {
  const x = store.get()[l];
  if (!x.on.includes(id)) change(l, { tabs: x.tabs.includes(id) ? x.tabs : [...x.tabs, id], open: id });
};
export const movePart = (l: LayoutId, id: PartId, to: number): void => {
  const order = store.get()[l].order.filter((x) => x !== id);
  order.splice(Math.max(0, Math.min(order.length, to)), 0, id);
  change(l, { order });
};
export const applyPreset = (l: LayoutId, p: Preset): void =>
  change(l, { on: [...PRESETS[p].on], tabs: [...PRESETS[p].tabs], open: null });
export const layoutNow = (l: LayoutId): Layout => store.get()[l];
export const restoreLayout = (l: LayoutId, was: Layout): void => store.set({ [l]: was });
export const toggleSliderSet = (m: PickerModel): void => {
  const { sliderSets } = store.get();
  const has = sliderSets.includes(m);
  if (has && sliderSets.length === 1) return; // the part needs one set; switch the part off instead
  store.set({
    sliderSets: has ? sliderSets.filter((x) => x !== m) : MODELS.filter((x) => x === m || sliderSets.includes(x)),
  });
};
export const toggleGrey = (): void => store.set({ grey: !store.get().grey });
/** the parts a layout shows, in order, and its tabs */
export const shown = (l: Layout): PartId[] => l.order.filter((id) => l.on.includes(id));
export const tabsOf = (l: Layout): ToolId[] => l.order.filter(isTool).filter((id) => l.tabs.includes(id));
