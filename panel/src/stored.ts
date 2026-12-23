// The panel's own settings: from the address (?theme=, for the host and the checks) or kept from the last time.

export const asked = new URLSearchParams(location.search);
export const stored = (name: string) => {
  try {
    return localStorage.getItem(`cspPicker.${name}`);
  } catch {
    return null;
  }
};
export const keep = (name: string, value: string) => {
  try {
    localStorage.setItem(`cspPicker.${name}`, value);
  } catch {}
};
export const pick = <const T extends string>(value: string | null, all: readonly T[], otherwise: NoInfer<T>): T =>
  all.includes(value as T) ? (value as T) : otherwise;
