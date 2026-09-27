import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CalorieRing } from "./calorie-ring";

describe("CalorieRing", () => {
  it("announces calories left", () => {
    render(<CalorieRing consumed={1500} target={2000} />);
    expect(screen.getByRole("img")).toHaveAccessibleName("500 kcal left of 2,000 kcal target, 1,500 eaten");
  });

  it("switches to over-target wording", () => {
    render(<CalorieRing consumed={2300} target={2000} />);
    expect(screen.getByRole("img")).toHaveAccessibleName("300 kcal over your 2,000 kcal target");
  });
});
