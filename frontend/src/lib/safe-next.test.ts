import { describe, expect, it } from "vitest";
import { HOME } from "@/lib/landing";
import { safeNext } from "@/lib/safe-next";

describe("safeNext", () => {
  it.each([
    ["/devices", "/devices"],
    ["/rules/abc?tab=when#x", "/rules/abc?tab=when#x"],
    ["/invite/tok_123", "/invite/tok_123"],
  ])("keeps the in-app path %s", (next, want) => {
    expect(safeNext(next)).toBe(want);
  });

  it.each([
    null,
    "",
    "devices",
    "//example.org/x",
    "/\\example.org/x",
    "/%5Cexample.org/x",
    "/%2F/example.org",
    "\\\\example.org",
    "https://example.org",
    "/\tjavascript:alert(1)",
    "/%0d%0aLocation:x",
    "/%E0%A4%A",
  ])("refuses %s", (next) => {
    expect(safeNext(next)).toBe(HOME);
  });
});
