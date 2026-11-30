import { describe, expect, it } from "vitest";

import {
  formatEuro,
  formatTaskName,
  fromDateTimeLocalValue,
  toDateTimeLocalValue,
} from "@/lib/format";

describe("datetime-local conversion", () => {
  it("round-trips a timestamp through the input value", () => {
    const original = "2030-06-15T10:30:00.000Z";

    expect(fromDateTimeLocalValue(toDateTimeLocalValue(original))).toBe(
      original,
    );
  });

  it("treats an empty input as no due date, both ways", () => {
    expect(toDateTimeLocalValue(null)).toBe("");
    expect(fromDateTimeLocalValue("")).toBeNull();
  });

  it("produces the format datetime-local inputs require", () => {
    expect(toDateTimeLocalValue("2030-06-15T10:30:00.000Z")).toMatch(
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/,
    );
  });
});

describe("formatEuro", () => {
  it.each([
    [0, "€0.00"],
    [12.5, "€12.50"],
    [0.0003, "€0.0003"],
    [0.12345678, "€0.1235"],
    [1234.5, "€1,234.50"],
  ])("formats %s as %s", (amount, expected) => {
    expect(formatEuro(amount)).toBe(expected);
  });
});

describe("formatTaskName", () => {
  it("names the three AI tasks and passes anything else through", () => {
    expect(formatTaskName("food_estimate")).toBe("Food estimate");
    expect(formatTaskName("email_triage")).toBe("Email triage");
    expect(formatTaskName("briefing")).toBe("Briefing");
    expect(formatTaskName("something_new")).toBe("something_new");
  });
});
