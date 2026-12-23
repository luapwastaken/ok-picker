// Which host shows the panel: Clip Studio's Windows or Android version, or Photoshop. In a plain browser ?platform= picks one.
import { host } from './bridge.ts';

const asked = new URLSearchParams(location.search).get('platform');
export const platform: 'windows' | 'android' | 'photoshop' =
  host ?? (asked === 'android' || asked === 'photoshop' ? asked : 'windows');
export const android = platform === 'android';
export const photoshop = platform === 'photoshop';
/** what a person does to a button here */
export const Tap = android ? 'Tap' : 'Click';
export const tap = Tap.toLowerCase();
/** icons in the title bar and on the small buttons */
export const ICON = android ? 18 : 14;
