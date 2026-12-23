// The ≡ menu.
import type { PointerEvent } from 'react';
import { COPY_FORMATS } from 'dt:shared/color/format.ts';
import {
  PICKER_STYLE_OPTIONS,
  setPickerModel,
  setPickerStyle,
  usePickerModel,
  usePickerStyle,
} from 'dt:renderer/ui/PickerStyles.tsx';
// @ts-expect-error build.mjs adds the setter
import { useCopyFormat, setCopyFormat } from 'dt:renderer/ui/CopyAs.tsx';
import { menu, type MenuItem } from 'dt:renderer/ui/menu.ts';
import { bridge } from './bridge.ts';
import { android, photoshop } from './platform.ts';
import type { PanelWindow } from './window.ts';

const MODELS = [
  ['hsb', 'HSB'],
  ['rgb', 'RGB'],
  ['hsl', 'HSL'],
  ['cmyk', '≈CMYK'],
  ['oklch', 'OKLCH'],
] as const;

/** what opens the menu at the button that was pressed */
export function usePanelMenu(win: PanelWindow): (event: PointerEvent<HTMLButtonElement>) => void {
  const style = usePickerStyle();
  const model = usePickerModel();
  const copyAs = useCopyFormat();
  return (event) => {
    const items: MenuItem[] = [
      {
        label: 'Style',
        submenu: PICKER_STYLE_OPTIONS.map((option) => ({
          label: option.label,
          checked: option.value === style,
          onSelect: () => setPickerStyle(option.value),
        })),
      },
      {
        label: 'Model',
        submenu: MODELS.map(([id, label]) => ({ label, checked: id === model, onSelect: () => setPickerModel(id) })),
      },
      {
        label: 'Copy as',
        submenu: COPY_FORMATS.map((format) => ({
          label: format.label,
          checked: format.id === copyAs,
          onSelect: () => setCopyFormat(format.id),
        })),
      },
      'separator',
      { label: 'Panel parts…', onSelect: win.openSheet },
      ...(android
        ? [
            {
              label: 'Display',
              submenu: [
                { label: 'Pop-up', checked: win.display === 'popup', onSelect: () => win.chooseDisplay('popup') },
                { label: 'Keep open', checked: win.display === 'tab', onSelect: () => win.chooseDisplay('tab') },
              ],
            },
            {
              label: 'Theme',
              submenu: [
                { label: 'Dark', checked: win.theme === 'dark', onSelect: () => win.chooseLook('dark') },
                { label: 'Light', checked: win.theme === 'light', onSelect: () => win.chooseLook('light') },
              ],
            },
          ]
        : []),
      {
        label: 'Size',
        submenu: [
          { label: 'Small', checked: win.density === 'small', onSelect: () => win.chooseDensity('small') },
          { label: 'Regular', checked: win.density === 'regular', onSelect: () => win.chooseDensity('regular') },
          { label: 'Large', checked: win.density === 'large', onSelect: () => win.chooseDensity('large') },
        ],
      },
    ];
    if (!photoshop)
      items.push(
        'separator',
        ...(android
          ? [
              { label: 'Pair with CSP…', onSelect: () => bridge.pair() },
              { label: 'Send report', onSelect: () => bridge.sendReport() },
            ]
          : [
              {
                label: 'Open with Clip Studio',
                checked: win.auto,
                onSelect: () => {
                  win.setAuto(!win.auto);
                  bridge.auto(!win.auto);
                },
              },
            ]),
      );
    menu.open(event.currentTarget.getBoundingClientRect(), items, {
      owner: event.currentTarget,
      width: android ? 220 : 180,
    });
  };
}
