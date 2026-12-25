// The 1.0 panel's pieces as parts, each in its Full and its Compact look, plus Sliders (A2). Composed from
// Design Tools' exported picker pieces, as compact.tsx was.
import { useLayoutEffect, useRef, useSyncExternalStore, type ReactNode } from 'react';
import { ArrowCounterClockwiseIcon, LockSimpleIcon, LockSimpleOpenIcon, WarningIcon } from '@phosphor-icons/react';
import { cssColor, hexToOklch, inSrgb, READOUT_TOL, toHex, toSrgbGamut, type Oklch } from 'dt:shared/color/index.ts';
import { fromHex } from 'dt:shared/color/picker.ts';
import { valueOf } from 'dt:shared/color/value.ts';
import type { PickerModel, PickerStyle } from 'dt:shared/types.ts';
import { COPY_FORMATS } from 'dt:shared/color/format.ts';
import { HexField } from 'dt:renderer/ui/HexField.tsx';
import { IconButton } from 'dt:renderer/ui/IconButton.tsx';
import { Icon } from 'dt:renderer/ui/Icon.tsx';
import { Tooltip } from 'dt:renderer/ui/Tooltip.tsx';
import { PickerChannel, channelProps } from 'dt:renderer/ui/PickerChannel.tsx';
import { PickerPlane } from 'dt:renderer/ui/PickerPlane.tsx';
import { PickerSquare } from 'dt:renderer/ui/PickerSquare.tsx';
import { PickerWheel } from 'dt:renderer/ui/PickerWheel.tsx';
import { PickerModelSelect, PickerSliders } from 'dt:renderer/ui/PickerNumbers.tsx';
import { Gamut, PickerOklch, SrgbFix } from 'dt:renderer/ui/PickerOklch.tsx';
import { HUE_HELD, VALUE_HELD } from 'dt:renderer/ui/PickerHold.tsx';
import {
  PickerStyles,
  toggleHueLock,
  toggleValueLock,
  useHueLock,
  useValueLock,
  usePickerModel,
  usePickerStyle,
} from 'dt:renderer/ui/PickerStyles.tsx';
import { NumberField } from 'dt:renderer/ui/NumberField.tsx';
import { CopyAs, copyColour, useCopyFormat } from 'dt:renderer/ui/CopyAs.tsx';
import type { MenuItem } from 'dt:renderer/ui/menu.ts';
import { roundTo } from 'dt:renderer/ui/scrub.ts';
import { pickFromScreen } from 'dt:renderer/ui/Picker.tsx';
import s from 'dt:renderer/ui/Picker.module.css';
import { ICON, Tap, tap } from '../platform.ts';
import { openMenu } from '../tools/kit.tsx';
import { settle, usePrevious } from './history.ts';
import { eyedropperArmed, subscribeEyedropper } from '../eyedropper.ts';
import { useParts } from './store.ts';
import type { PartProps } from './types.ts';

const MODEL_NAME: Record<PickerModel, string> = { hsb: 'HSB', rgb: 'RGB', hsl: 'HSL', oklch: 'OKLCH', cmyk: '≈CMYK' };
const WARN = 'Outside sRGB: shown clipped, and kept until you change it. ' + `${Tap} to use the sRGB colour`;
const VALUE_TIP = 'How light the colour looks in grey';
const HOLD_VALUE = 'Hold value: the grey stays the same while you change hue and chroma';
const HOLD_HUE = 'Hold hue: the hue stays the same while you drag';
const hasModels = (style: PickerStyle) => style === 'square' || style === 'wheel';

const useSrgbOf = (p: PartProps) => () => {
  p.g.onBegin();
  p.onChange(toSrgbGamut(p.value));
};

/** a model's channels as track rows: bare tracks with their letter (Compact), or tracks with their fields (Full) */
function ChannelRows({ p, model, bare }: { p: PartProps; model: PickerModel; bare: boolean }) {
  const hueHeld = useHueLock();
  const list = p.colour.channels(model);
  const locked = (ch: (typeof list)[number]) =>
    ch.carrier ? VALUE_HELD : hueHeld && ch.label === 'H' ? HUE_HELD : undefined;
  if (!bare)
    return (
      <div className={s.chans}>
        {list.map((ch) => (
          <PickerChannel key={ch.label} {...channelProps(ch)} locked={locked(ch)} {...p.g} />
        ))}
      </div>
    );
  return (
    <div className="cchans">
      {list.map((ch) => (
        <div className="crow" key={ch.label}>
          <span className="lbl">{ch.label}</span>
          <PickerChannel bare {...channelProps(ch)} locked={locked(ch)} {...p.g} />
        </div>
      ))}
    </div>
  );
}

/** the four styles, and the model of the ones whose area can show several */
export function StylesPart() {
  const style = usePickerStyle();
  const model = usePickerModel();
  return (
    <div className="ptop">
      <PickerStyles />
      {hasModels(style) && <PickerModelSelect model={model} />}
    </div>
  );
}

/** the active style's main control: the square or wheel, the sliders, or the OKLCH plane */
export function AreaPart(p: PartProps) {
  const style = usePickerStyle();
  const model = usePickerModel();
  const { colour, g, value } = p;
  const box = useRef<HTMLDivElement>(null);
  // Full: the wheel fills whichever of the area's width and height is smaller (CSS can't: the area's height comes from
  // the flex layout, which container units read as 0)
  useLayoutEffect(() => {
    const el = box.current;
    if (!el || style !== 'wheel') return;
    const ro = new ResizeObserver(() =>
      el.style.setProperty(
        '--pwheel',
        `${Math.max(p.layout === 'docked' ? 90 : 150, Math.min(el.clientWidth, el.clientHeight))}px`,
      ),
    );
    ro.observe(el);
    return () => ro.disconnect();
  }, [style, p.layout]);
  if (p.layout === 'compact') {
    return (
      <div className="cmain" data-style={style}>
        <div className="cin">
          {style === 'square' && <PickerSquare area={colour.area(model)} {...g} />}
          {style === 'wheel' && <PickerWheel area={colour.area(model, true)} {...g} />}
          {style === 'sliders' && <ChannelRows p={p} model={model} bare />}
          {style === 'oklch' && (
            <>
              <PickerPlane
                value={value}
                target={colour.target}
                chroma={colour.chroma}
                onSlide={colour.slide}
                {...g}
                onChange={colour.retarget}
              />
              <ChannelRows p={p} model="oklch" bare />
            </>
          )}
        </div>
      </div>
    );
  }
  return (
    <div className="parea" data-style={style} ref={box}>
      {style === 'square' && <PickerSquare area={colour.area(model)} {...g} />}
      {style === 'wheel' && <PickerWheel area={colour.area(model, true)} {...g} />}
      {style === 'sliders' &&
        (p.layout === 'docked' ? (
          <ChannelRows p={p} model={model} bare />
        ) : (
          <PickerSliders model={model} channels={colour.channels(model)} {...g} />
        ))}
      {style === 'oklch' && (
        <PickerOklch
          value={value}
          channels={colour.channels('oklch')}
          target={colour.target}
          chroma={colour.chroma}
          onSlide={colour.slide}
          onMax={colour.max}
          {...g}
          onChange={colour.retarget}
        />
      )}
      {style === 'oklch' && <Gamut value={value} target={colour.target} onUse={useSrgbOf(p)} />}
      {style === 'sliders' && model === 'cmyk' && <p className={s.note}>≈ Estimate from sRGB, no ICC profile</p>}
    </div>
  );
}

/** the model's numbers, under Square and Wheel; its menu too where the style row, which has it, is off */
export function NumbersPart(p: PartProps) {
  const style = usePickerStyle();
  const model = usePickerModel();
  const parts = useParts();
  if (!hasModels(style)) return null;
  const channels = p.colour.channels(model);
  return (
    <>
      {!parts[p.layout].on.includes('styles') && (
        <div className="pmodel">
          <PickerModelSelect model={model} />
        </div>
      )}
      <div className="pnums" data-n={channels.length}>
        {channels.map((ch) => (
          <NumberField
            key={ch.label}
            label={ch.label}
            value={ch.value}
            min={ch.min}
            max={ch.max}
            step={ch.step}
            precision={ch.precision}
            unit={ch.unit}
            wrap={ch.wrap}
            {...p.g}
            onChange={ch.type ?? ch.set}
          />
        ))}
      </div>
      {model === 'cmyk' && <p className={s.note}>≈ Estimate from sRGB, no ICC profile</p>}
    </>
  );
}

/** A2: one or more slider sets, whatever the style, chosen in Panel parts */
export function SlidersPart(p: PartProps) {
  const { sliderSets } = useParts();
  return (
    <div className="psliders">
      {sliderSets.map((m) => (
        <section key={m} className="pset" aria-label={`${MODEL_NAME[m]} sliders`}>
          {sliderSets.length > 1 && <span className="plabel">{MODEL_NAME[m]}</span>}
          <ChannelRows p={p} model={m} bare={p.layout !== 'full'} />
        </section>
      ))}
    </div>
  );
}

/** a hold: a lock beside what it holds, closed and lit while it is on */
function Hold({
  label,
  tip,
  on,
  onToggle,
  children,
}: {
  label: string;
  tip: string;
  on: boolean;
  onToggle(): void;
  children?: ReactNode;
}) {
  return (
    <Tooltip content={tip}>
      <button type="button" className="cbtn" aria-label={label} aria-pressed={on} onClick={onToggle}>
        {on ? <LockSimpleIcon size={ICON} weight="fill" /> : <LockSimpleOpenIcon size={ICON} />}
        {children}
      </button>
    </Tooltip>
  );
}

/** the colour's Value with its hold, the hue's hold, and Match */
export function HoldsPart(p: PartProps) {
  const hueHeld = useHueLock();
  const valueHeld = useValueLock();
  const { colour, value } = p;
  const setValue = (t: number) => {
    colour.begin();
    colour.setValue(t);
  };
  const matches = (): MenuItem[] => [
    { header: 'Match the value of' },
    ...p.match!.map((m) => ({
      label: m.name,
      swatch: cssColor(m.oklch),
      hint: (valueOf(m.oklch) * 100).toFixed(1),
      onSelect: () => setValue(valueOf(m.oklch)),
    })),
  ];
  return (
    <div className="chold" role="group" aria-label="Hold">
      <div className="cvalue">
        <Tooltip content={VALUE_TIP}>
          <span>
            <NumberField
              label="Value"
              value={roundTo((colour.target ?? valueOf(value)) * 100, 1)}
              min={0}
              max={100}
              step={0.5}
              precision={1}
              onBegin={colour.begin}
              onChange={(x) => colour.setValue(x / 100)}
            />
          </span>
        </Tooltip>
        <Hold label="Hold value" tip={HOLD_VALUE} on={valueHeld} onToggle={toggleValueLock} />
      </div>
      <Hold label="Hold hue" tip={HOLD_HUE} on={hueHeld} onToggle={toggleHueLock}>
        Hue
      </Hold>
      {p.match && p.match.length > 0 && (
        <Tooltip content="Match the value of another colour">
          <button
            type="button"
            className="cbtn"
            aria-label="Match value"
            aria-haspopup="menu"
            onClick={(event) => openMenu(event.currentTarget, matches(), 260)}
          >
            Match
          </button>
        </Tooltip>
      )}
      {valueHeld && colour.target === null && <span className="cnote">Nothing to hold at black or white</span>}
    </div>
  );
}

/** C2: the colour before the last change; a tap goes back, a second tap swaps again */
function Previous({ p }: { p: PartProps }) {
  const now = toHex(p.value).toLowerCase();
  const prev = usePrevious(now);
  if (!prev) return null;
  const goBack = () => {
    settle(now); // however short it was there: a second tap brings it back
    p.set(hexToOklch(prev));
  };
  return (
    <Tooltip content={`Previous colour: ${tap} to go back`}>
      <button
        type="button"
        className="prev"
        aria-label={`Previous colour ${prev}`}
        style={{ background: prev }}
        onClick={goBack}
      >
        <ArrowCounterClockwiseIcon size={12} weight="bold" />
      </button>
    </Tooltip>
  );
}

/** the hex field with the previous colour, the eyedropper (Full) and copy */
export function HexPart(p: PartProps) {
  const format = useCopyFormat();
  const style = usePickerStyle();
  const { value } = p;
  const outside = !inSrgb(value, READOUT_TOL);
  const armed = useSyncExternalStore(subscribeEyedropper, eyedropperArmed);
  const useSrgb = useSrgbOf(p);
  const pick = async () => {
    const got = await pickFromScreen();
    if (got && got !== toHex(value)) p.set(fromHex(got, value[2]));
  };
  if (p.layout !== 'full') {
    return (
      <div className="crow1">
        <Previous p={p} />
        <div className="chex">
          <HexField value={value} steered onBegin={p.g.onBegin} onChange={p.onChange} />
          {outside && (
            <Tooltip content={WARN}>
              <button type="button" className="cwarn" aria-label={WARN} onClick={useSrgb}>
                <WarningIcon size={ICON} weight="fill" />
              </button>
            </Tooltip>
          )}
        </div>
        <IconButton icon="colorize" size="sm" label="Eyedropper" latched={armed} onClick={() => void pick()} />
        <IconButton
          icon="content_copy"
          size="sm"
          label={`Copy ${COPY_FORMATS.find((f) => f.id === format)!.label}`}
          onClick={() => void copyColour(value)}
        />
      </div>
    );
  }
  return (
    <>
      <div className={`${s.hexRow} phex`}>
        <Previous p={p} />
        <HexField value={value} steered className={s.hex} onBegin={p.g.onBegin} onChange={p.onChange} />
        <IconButton icon="colorize" label="Eyedropper" latched={armed} onClick={() => void pick()} />
        <span className="copywide">
          <CopyAs value={value} />
        </span>
        <span className="copynarrow">
          <IconButton
            icon="content_copy"
            label={`Copy ${COPY_FORMATS.find((f) => f.id === format)!.label}`}
            onClick={() => void copyColour(value)}
          />
        </span>
      </div>
      {style !== 'oklch' && outside && (
        <>
          <p className={s.outside}>
            <Icon name="warning" size={14} />
            Outside sRGB: shown clipped, and kept until you change it
          </p>
          <SrgbFix value={value} onUse={useSrgb} />
        </>
      )}
    </>
  );
}
