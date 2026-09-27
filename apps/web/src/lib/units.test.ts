import { describe, expect, it } from "vitest";

import { cmToFeetInches, feetInchesToCm, formatHeight, formatWeight, kgToLb, lbToKg, round1 } from "./units";

describe("units", () => {
  it("converts weight both ways", () => {
    expect(round1(lbToKg(154))).toBe(69.9);
    expect(Math.round(kgToLb(70))).toBe(154);
  });

  it("converts height both ways", () => {
    expect(round1(feetInchesToCm(5, 9))).toBe(175.3);
    expect(cmToFeetInches(175)).toEqual({ feet: 5, inches: 9 });
    expect(cmToFeetInches(182.88)).toEqual({ feet: 6, inches: 0 });
  });

  it("formats for the chosen system", () => {
    expect(formatWeight(70, "metric")).toBe("70 kg");
    expect(formatWeight(70, "imperial")).toBe("154 lb");
    expect(formatHeight(175, "imperial")).toBe("5′ 9″");
  });
});
