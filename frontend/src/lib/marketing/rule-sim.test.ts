import { describe, expect, it } from "vitest";
import { canSwitchByHand, createSim, evaluate, ruleStatus, setMode, setOn, setQuiet, setReset, startEvent, switchByHand, tick, why, type SimState } from "./rule-sim";

const still = () => 0.5; // jitter 0: readings are exactly the base value

/** Feed readings straight to the rule, one simulated second each. */
function feed(st: SimState, values: (number | null)[]) {
  for (const v of values) {
    st.t++;
    st.v = v;
    evaluate(st);
  }
}

const codes = (st: SimState) => st.log.map((e) => e.code).reverse();

describe("rule simulation", () => {
  it("ignores a spike shorter than the hold time", () => {
    const st = createSim("greenhouse", still); // above 30 °C for 5 s
    feed(st, [31, 31, 31, 29]);
    expect(st.fired).toBe(false);
    expect(st.out).toBe(false);
    expect(codes(st)).toContain("spike");
  });

  it("fires once the condition holds for the hold time, and switches the output", () => {
    const st = createSim("greenhouse", still);
    feed(st, [31, 31, 31, 31, 31]);
    expect(st.fired).toBe(true);
    expect(st.out).toBe(true);
    expect(ruleStatus(st).kind).toBe("fired");
    expect(codes(st)).toEqual(expect.arrayContaining(["holding", "fired", "switched", "confirmed"]));
  });

  it("re-arms only past the reset level (hysteresis), then switches back", () => {
    const st = createSim("greenhouse", still); // on above 30, reset below 28
    feed(st, [31, 31, 31, 31, 31]);
    feed(st, [29.5, 28.5, 28]);
    expect(st.fired).toBe(true);
    expect(st.out).toBe(true);
    feed(st, [27.9]);
    expect(st.fired).toBe(false);
    expect(st.out).toBe(false);
    expect(st.switches).toBe(2);
  });

  it("waits out the minimum interval before firing again", () => {
    const st = createSim("greenhouse", still); // interval 20 s
    feed(st, [31, 31, 31, 31, 31, 27, 31, 31, 31, 31, 31]);
    expect(st.fired).toBe(false);
    expect(ruleStatus(st).kind).toBe("waiting");
    expect(codes(st)).toContain("waiting");
    feed(st, Array(15).fill(31));
    expect(st.fired).toBe(true);
  });

  it("treats a missing reading as unknown: nothing fires, re-arms or switches", () => {
    const st = createSim("greenhouse", still);
    feed(st, [31, 31, 31, 31, 31]);
    feed(st, [null, null, null]);
    expect(ruleStatus(st).kind).toBe("unknown");
    expect(why(st)).toBe("unknown");
    expect(st.fired).toBe(true);
    expect(st.out).toBe(true);
    const fresh = createSim("greenhouse", still);
    feed(fresh, [null, null, null, null, null, null]);
    expect(fresh.fired).toBe(false);
    expect(fresh.held).toBe(0);
  });

  it("a quiet sensor produces no readings until it reports again", () => {
    const st = createSim("tank", still);
    setQuiet(st, true);
    for (let i = 0; i < 5; i++) tick(st, still);
    expect(st.hist.slice(-5)).toEqual([null, null, null, null, null]);
    setQuiet(st, false);
    tick(st, still);
    expect(st.v).not.toBeNull();
  });

  it("in manual mode the rule only alerts; a person switches", () => {
    const st = createSim("greenhouse", still);
    setMode(st, "manual");
    feed(st, [31, 31, 31, 31, 31]);
    expect(st.fired).toBe(true);
    expect(st.out).toBe(false);
    expect(why(st)).toBe("manualFired");
    expect(canSwitchByHand(st)).toBe(true);
    switchByHand(st);
    expect(st.out).toBe(true);
  });

  it("the tank rule stops the pump below the level and starts it again above the reset", () => {
    const st = createSim("tank", still); // below 20 % for 3 s → pump off; back above 30 % → on
    expect(st.out).toBe(true);
    feed(st, [19, 18, 18]);
    expect(st.out).toBe(false);
    feed(st, [25, 30]);
    expect(st.out).toBe(false);
    feed(st, [31]);
    expect(st.out).toBe(true);
  });

  it("the machine line never restarts by itself; a person restarts it after re-arm", () => {
    const st = createSim("line", still); // above 1.5 g for 10 s → stop + notify; re-arm below 1.0 g
    feed(st, Array(10).fill(1.8));
    expect(st.out).toBe(false);
    expect(codes(st)).toContain("notify");
    expect(why(st)).toBe("firedStays");
    expect(canSwitchByHand(st)).toBe(false);
    feed(st, [0.5]);
    expect(st.fired).toBe(false);
    expect(st.out).toBe(false);
    expect(codes(st)).toContain("staysOff");
    expect(why(st)).toBe("stoppedRearmed");
    expect(canSwitchByHand(st)).toBe(true);
    switchByHand(st);
    expect(st.out).toBe(true);
    expect(canSwitchByHand(st)).toBe(false);
  });

  it("keeps a gap between the turn-on and reset levels", () => {
    const st = createSim("greenhouse", still);
    setOn(st, 27.5);
    expect(st.reset).toBeLessThan(st.on);
    setReset(st, 29);
    expect(st.reset).toBe(27);
    const tank = createSim("tank", still);
    setReset(tank, 10);
    expect(tank.reset).toBeGreaterThan(tank.on);
  });

  it("the visitor's event drives the reading over the rule on its own", () => {
    const st = createSim("line", still);
    startEvent(st);
    for (let i = 0; i < 40; i++) tick(st, still);
    expect(st.out).toBe(false);
    expect(codes(st)).toEqual(expect.arrayContaining(["event", "fired", "notify"]));
  });

  it("keeps 90 readings of history", () => {
    const st = createSim("greenhouse", still);
    for (let i = 0; i < 100; i++) tick(st, still);
    expect(st.hist).toHaveLength(90);
  });
});
