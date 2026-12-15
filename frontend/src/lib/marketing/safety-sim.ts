/**
 * The safeguards chart on How it works (DESIGN.md §10): one fixed, noisy
 * greenhouse temperature (120 readings, one every 5 s: ten minutes) and how
 * often a fan rule on it would switch with each safeguard on or off. Pure,
 * so the counts are unit-tested (none on: 24 switches; all on: 2).
 */

export const SAFETY_N = 120;
export const SAFETY_ON = 30;
export const SAFETY_RESET = 28;

export const SAFETY_SERIES: number[] = Array.from(
  { length: SAFETY_N },
  (_, i) => 26 + 5.2 * Math.sin((Math.PI * i) / (SAFETY_N - 1)) + 0.95 * Math.sin(i * 1.7) + 0.55 * Math.sin(i * 0.63 + 1),
);

export type Safeguards = { hold: boolean; hysteresis: boolean; interval: boolean };

/** When the fan would run ([start, end] reading indexes) and how many times it switches. */
export function simulateSafety({ hold, hysteresis, interval }: Safeguards): { spans: [number, number][]; switches: number } {
  const off = hysteresis ? SAFETY_RESET : SAFETY_ON;
  const holdFor = hold ? 4 : 1;
  const gap = interval ? 30 : 0;
  let on = false, held = 0, last = -1e9, switches = 0, start = 0;
  const spans: [number, number][] = [];
  SAFETY_SERIES.forEach((v, i) => {
    if (!on) {
      held = v > SAFETY_ON ? held + 1 : 0;
      if (held >= holdFor && i - last >= gap) {
        on = true;
        last = i;
        start = i;
        switches++;
      }
    } else if (v < off) {
      on = false;
      held = 0;
      spans.push([start, i]);
      switches++;
    }
  });
  if (on) spans.push([start, SAFETY_N - 1]);
  return { spans, switches };
}
