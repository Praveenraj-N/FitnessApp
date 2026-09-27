import { describe, expect, it } from "vitest";

import {
  boundsError,
  checkPhotoFile,
  describeRate,
  formatMeasurement,
  fromDisplayLength,
  fromDisplayWeight,
  parseOptional,
  toDisplayLength,
  toDisplayWeight,
} from "./progress";

describe("unit conversion", () => {
  it("round-trips weight and length", () => {
    expect(toDisplayWeight(70, "imperial")).toBe(154.3);
    expect(fromDisplayWeight(154.3, "imperial")).toBeCloseTo(70, 1);
    expect(toDisplayLength(81.3, "imperial")).toBe(32);
    expect(fromDisplayLength(32, "imperial")).toBeCloseTo(81.28);
    expect(fromDisplayWeight(71.2, "metric")).toBe(71.2);
  });

  it("formats signed changes with a real minus sign", () => {
    expect(formatMeasurement("waist_cm", -2.5, "metric", { signed: true })).toBe("−2.5 cm");
    expect(formatMeasurement("body_fat_pct", 0.4, "metric", { signed: true })).toBe("+0.4%");
    expect(formatMeasurement("weight_kg", 71.24, "metric")).toBe("71.2 kg");
  });
});

describe("describeRate", () => {
  it("describes direction without judgement", () => {
    expect(describeRate(-0.4, 72, "metric")).toEqual({
      text: "Down 0.4 kg a week",
      short: "−0.4 kg",
      fast: false,
    });
    expect(describeRate(0.3, 60, "metric")).toEqual({
      text: "Up 0.3 kg a week",
      short: "+0.3 kg",
      fast: false,
    });
    expect(describeRate(0.01, 60, "metric")?.text).toBe("Holding steady");
    expect(describeRate(null, 60, "metric")).toBeNull();
  });

  it("flags loss faster than 1% of body weight a week", () => {
    expect(describeRate(-1.2, 80, "metric")?.fast).toBe(true);
    expect(describeRate(-0.7, 80, "metric")?.fast).toBe(false);
  });
});

describe("form parsing and file checks", () => {
  it("parses optional numbers", () => {
    expect(parseOptional("")).toBeNull();
    expect(parseOptional(" 71,5 ")).toBe(71.5);
    expect(parseOptional("abc")).toBeNaN();
    expect(parseOptional("-3")).toBeNaN();
  });

  it("rejects oversized and non-image files before upload", () => {
    const file = (name: string, type: string, size: number) =>
      new File([new Uint8Array(size)], name, { type });
    expect(checkPhotoFile(file("a.jpg", "image/jpeg", 100))).toBeNull();
    expect(checkPhotoFile(file("a.heic", "", 100))).toBeNull();
    expect(checkPhotoFile(file("a.pdf", "application/pdf", 100))).toMatch(/JPEG/);
    expect(checkPhotoFile(file("a.jpg", "image/jpeg", 10 * 1024 * 1024 + 1))).toMatch(/10 MB/);
    expect(checkPhotoFile(file("a.jpg", "image/jpeg", 0))).toMatch(/empty/);
  });
});

describe("boundsError", () => {
  it("explains limits in the user's unit", () => {
    expect(boundsError("weight_kg", 70, "metric")).toBeNull();
    expect(boundsError("weight_kg", 5, "metric")).toBe("Enter a value between 20 kg and 500 kg.");
    expect(boundsError("waist_cm", 10, "imperial")).toBe("Enter a value between 11.8 in and 118.1 in.");
    expect(boundsError("arm_cm", Number.NaN, "metric")).toBe("Enter a number.");
  });
});
