import { describe, expect, it } from "vitest";
import { simulateSafety } from "./safety-sim";

describe("safeguards chart", () => {
  it("switches 24 times with no safeguards and twice with all three", () => {
    expect(simulateSafety({ hold: false, hysteresis: false, interval: false }).switches).toBe(24);
    expect(simulateSafety({ hold: true, hysteresis: true, interval: true }).switches).toBe(2);
  });

  it("each safeguard alone already cuts the switching", () => {
    const none = simulateSafety({ hold: false, hysteresis: false, interval: false }).switches;
    for (const one of [{ hold: true }, { hysteresis: true }, { interval: true }]) {
      expect(simulateSafety({ hold: false, hysteresis: false, interval: false, ...one }).switches).toBeLessThan(none);
    }
  });

  it("every span ends after it starts", () => {
    for (const s of simulateSafety({ hold: false, hysteresis: false, interval: false }).spans) expect(s[1]).toBeGreaterThan(s[0]);
  });
});
