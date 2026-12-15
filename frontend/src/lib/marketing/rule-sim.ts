/**
 * The public site's rule simulation (DESIGN.md §10): one sensor, one rule,
 * one output, stepped once per simulated second in the browser. Nothing here
 * reaches a device. It mirrors the real engine's behaviour so the page never
 * promises something the product doesn't do:
 *
 * - hold time (`for_duration`): the condition must hold this many seconds;
 *   a shorter spike is ignored;
 * - hysteresis: once fired, the rule re-arms only past the reset level;
 * - minimum interval (`cooldown`): a floor between two firings;
 * - a missing reading is unknown: nothing fires, re-arms or clears;
 * - manual mode: the rule only alerts, a person switches;
 * - `clears: false`: nothing runs on re-arm (the machine line never
 *   restarts by itself; a person restarts it).
 *
 * Pure and deterministic given `random`, so it is unit-tested; the React
 * component only renders it and owns the timer. Words live in copy/sim.ts.
 */

export type ScenarioKey = "greenhouse" | "tank" | "coldroom" | "line";
export const SCENARIO_KEYS: ScenarioKey[] = ["greenhouse", "tank", "coldroom", "line"];

export type Scenario = {
  key: ScenarioKey;
  unit: string;
  decimals: number;
  step: number;
  min: number;
  max: number;
  /** The chart's value range. */
  view: [number, number];
  dir: "above" | "below";
  on: number;
  reset: number;
  hold: number;
  interval: number;
  start: number;
  noise: number;
  /** The output's state when the simulation starts. */
  initialOut: boolean;
  /** What the rule sets the output to when it fires. */
  act: boolean;
  /** Whether re-arming sets the output back (`!act`). */
  clears: boolean;
  /** Whether firing also sends a notification (logged). */
  notifies: boolean;
  /** Ticks the visitor's event (Sunny spell, Big draw, …) lasts. */
  eventTicks: number;
  /** The reading's next base value (before noise). */
  drift: (v: number, out: boolean, eventActive: boolean) => number;
};

export const SCENARIOS: Record<ScenarioKey, Scenario> = {
  greenhouse: {
    key: "greenhouse", unit: "°C", decimals: 1, step: 0.5, min: 20, max: 38, view: [23, 35],
    dir: "above", on: 30, reset: 28, hold: 5, interval: 20, start: 27, noise: 0.45,
    initialOut: false, act: true, clears: true, notifies: false, eventTicks: 25,
    drift: (v, out, ev) => v + ((out ? 25 : 32.5) + (ev ? 5 : 0) - v) * 0.07,
  },
  tank: {
    key: "tank", unit: "%", decimals: 0, step: 1, min: 0, max: 100, view: [0, 70],
    dir: "below", on: 20, reset: 30, hold: 3, interval: 15, start: 45, noise: 0.6,
    initialOut: true, act: false, clears: true, notifies: false, eventTicks: 25,
    drift: (v, out, ev) => v + (out ? -1.1 : 0.7) - (ev ? 2.5 : 0),
  },
  coldroom: {
    key: "coldroom", unit: "°C", decimals: 1, step: 0.5, min: -24, max: 0, view: [-22, -4],
    dir: "above", on: -15, reset: -17, hold: 6, interval: 30, start: -18.5, noise: 0.35,
    initialOut: false, act: true, clears: true, notifies: true, eventTicks: 25,
    drift: (v, _out, ev) => v + ((ev ? -6 : -19) - v) * 0.06,
  },
  line: {
    key: "line", unit: "g", decimals: 2, step: 0.05, min: 0, max: 3, view: [0, 2.6],
    dir: "above", on: 1.5, reset: 1, hold: 10, interval: 30, start: 0.8, noise: 0.12,
    initialOut: true, act: false, clears: false, notifies: true, eventTicks: 25,
    drift: (v, out, ev) => v + ((!out ? 0.05 : ev ? 2.2 : 0.8) - v) * 0.12,
  },
};

/** One line of the history; `code` picks the words in copy/sim.ts. */
export type LogEntry = {
  t: number;
  kind: "info" | "in" | "fire" | "cmd" | "ok";
  code:
    | "started" | "holding" | "spike" | "waiting" | "fired" | "manualWould" | "notify" | "rearmed" | "staysOff"
    | "switched" | "confirmed" | "event" | "quiet" | "reporting" | "manual" | "auto";
  value?: number;
  n?: number;
  m?: number;
  out?: boolean;
  by?: "rule" | "cleared" | "hand";
};

export type SimState = {
  sc: Scenario;
  t: number;
  /** The reading now; null while the sensor is quiet (unknown). */
  v: number | null;
  base: number;
  /** The last 90 readings (null = no reading), oldest first. */
  hist: (number | null)[];
  on: number;
  reset: number;
  hold: number;
  interval: number;
  out: boolean;
  mode: "auto" | "manual";
  drive: "auto" | "hand";
  hand: number;
  quiet: boolean;
  eventLeft: number;
  held: number;
  fired: boolean;
  last: number;
  blocked: boolean;
  log: LogEntry[];
  switches: number;
};

export const HISTORY = 90;
const LOG_MAX = 14;

const clamp = (sc: Scenario, v: number) => Math.min(sc.max, Math.max(sc.min, v));
const jitter = (sc: Scenario, random: () => number) => (random() * 2 - 1) * sc.noise;

function log(st: SimState, e: Omit<LogEntry, "t">) {
  st.log.unshift({ t: st.t, ...e });
  if (st.log.length > LOG_MAX) st.log.length = LOG_MAX;
}

/** A small seeded random source: a fresh run starts from the same calm
 * history on the server and in the browser, so the page hydrates cleanly. */
export function seeded(seed = 1): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** A fresh run: a calm minute of history (the visitor watches the rule act, rather than finding it done). */
export function createSim(key: ScenarioKey, random: () => number = seeded()): SimState {
  const sc = SCENARIOS[key];
  const st: SimState = {
    sc, t: 0, v: sc.start, base: sc.start, hist: [], on: sc.on, reset: sc.reset, hold: sc.hold, interval: sc.interval,
    out: sc.initialOut, mode: "auto", drive: "auto", hand: sc.start, quiet: false, eventLeft: 0,
    held: 0, fired: false, last: -1e9, blocked: false, log: [], switches: 0,
  };
  st.hist = Array.from({ length: 60 }, () => sc.start + jitter(sc, random));
  log(st, { kind: "info", code: "started", out: st.out });
  return st;
}

/** The condition (`cond`) and the re-arm test (`clr`) at the current settings. */
export const meetsOn = (st: SimState, v: number) => (st.sc.dir === "above" ? v > st.on : v < st.on);
export const pastReset = (st: SimState, v: number) => (st.sc.dir === "above" ? v < st.reset : v > st.reset);

function setOut(st: SimState, o: boolean, by: LogEntry["by"]) {
  if (st.out === o) return;
  st.out = o;
  st.switches++;
  log(st, { kind: "cmd", code: "switched", out: o, by });
  log(st, { kind: "ok", code: "confirmed", out: o });
}

/** The rule's decision for the current reading (pure but for `st`). */
export function evaluate(st: SimState) {
  if (st.v == null) return; // unknown: nothing changes, nothing fires, nothing clears
  const v = st.v;
  if (!st.fired) {
    if (meetsOn(st, v)) {
      st.held++;
      if (st.held === 1 && st.hold > 0) log(st, { kind: "in", code: "holding", value: v, n: st.hold });
      if (st.held >= Math.max(1, st.hold)) {
        const wait = st.interval - (st.t - st.last);
        if (wait > 0) {
          if (!st.blocked) log(st, { kind: "info", code: "waiting", n: st.t - st.last, m: wait });
          st.blocked = true;
          return;
        }
        st.fired = true;
        st.last = st.t;
        st.blocked = false;
        log(st, { kind: "fire", code: "fired", n: st.hold });
        if (st.mode === "auto") setOut(st, st.sc.act, "rule");
        else log(st, { kind: "info", code: "manualWould" });
        if (st.sc.notifies) log(st, { kind: "cmd", code: "notify" });
      }
    } else {
      if (st.held && st.held < st.hold) log(st, { kind: "info", code: "spike", n: st.held });
      st.held = 0;
      st.blocked = false;
    }
  } else if (pastReset(st, v)) {
    st.fired = false;
    st.held = 0;
    log(st, { kind: "fire", code: "rearmed" });
    if (!st.sc.clears) {
      if (st.out === st.sc.act) log(st, { kind: "info", code: "staysOff" });
    } else if (st.mode === "auto") setOut(st, !st.sc.act, "cleared");
  }
}

/** One simulated second: move the reading, then evaluate. */
export function tick(st: SimState, random: () => number = Math.random) {
  const sc = st.sc;
  st.t++;
  const eventActive = st.eventLeft > 0;
  if (st.eventLeft > 0) st.eventLeft--;
  st.base = clamp(sc, st.drive === "auto" ? sc.drift(st.base, st.out, eventActive) : st.base + (st.hand - st.base) * 0.5);
  st.v = st.quiet ? null : clamp(sc, st.base + jitter(sc, random));
  st.hist.push(st.v);
  if (st.hist.length > HISTORY) st.hist.shift();
  evaluate(st);
}

// ---- What the visitor can do ------------------------------------------------

export function startEvent(st: SimState) {
  st.eventLeft = st.sc.eventTicks;
  if (st.drive === "hand") st.drive = "auto";
  log(st, { kind: "info", code: "event" });
}

export function setQuiet(st: SimState, quiet: boolean) {
  st.quiet = quiet;
  log(st, { kind: "info", code: quiet ? "quiet" : "reporting" });
}

export function setMode(st: SimState, mode: "auto" | "manual") {
  st.mode = mode;
  log(st, { kind: "info", code: mode });
}

export function setDrive(st: SimState, drive: "auto" | "hand") {
  st.drive = drive;
  if (drive === "hand") st.hand = st.v ?? st.base;
}

/** The turn-on level; the reset level follows so there is always a gap. */
export function setOn(st: SimState, value: number) {
  st.on = value;
  const gapGone = st.sc.dir === "above" ? st.reset >= value : st.reset <= value;
  if (gapGone) st.reset = value + (st.sc.dir === "above" ? -1 : 1) * st.sc.step;
}

/** The reset level; refused on the wrong side of the turn-on level. */
export function setReset(st: SimState, value: number) {
  const ok = st.sc.dir === "above" ? value < st.on : value > st.on;
  st.reset = ok ? value : st.on + (st.sc.dir === "above" ? -1 : 1) * st.sc.step;
}

/** Whether the visitor may switch the output by hand right now: always in
 * manual mode, and to restart an output that never restarts by itself once
 * the rule has re-armed. */
export function canSwitchByHand(st: SimState) {
  return st.mode === "manual" || (!st.sc.clears && !st.fired && st.out === st.sc.act);
}

export function switchByHand(st: SimState) {
  if (canSwitchByHand(st)) setOut(st, !st.out, "hand");
}

// ---- What it shows -----------------------------------------------------------

export type RuleStatus =
  | { kind: "unknown" }
  | { kind: "fired" }
  | { kind: "waiting"; left: number }
  | { kind: "holding"; held: number }
  | { kind: "armed" };

export function ruleStatus(st: SimState): RuleStatus {
  if (st.v == null) return { kind: "unknown" };
  if (st.fired) return { kind: "fired" };
  if (st.blocked) return { kind: "waiting", left: st.interval - (st.t - st.last) };
  if (st.held) return { kind: "holding", held: st.held };
  return { kind: "armed" };
}

/** Which plain-language explanation applies now (copy/sim.ts words it). */
export type Why = "unknown" | "manualFired" | "firedStays" | "stoppedRearmed" | "fired" | "waiting" | "holding" | "inRange";

export function why(st: SimState): Why {
  if (st.v == null) return "unknown";
  if (st.fired && st.mode === "manual") return "manualFired";
  if (st.fired && !st.sc.clears) return "firedStays";
  if (!st.sc.clears && st.out === st.sc.act) return "stoppedRearmed";
  if (st.fired) return "fired";
  if (st.blocked) return "waiting";
  if (st.held) return "holding";
  return "inRange";
}
