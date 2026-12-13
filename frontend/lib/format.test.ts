import { describe, expect, it } from "vitest";
import { money } from "@/lib/format";

describe("money", () => {
  it("writes whole units by default so amounts line up", () => {
    expect(money("2870.4", "EUR")).toBe("EUR 2,870");
    expect(money(5256, "EUR")).toBe("EUR 5,256");
  });

  it("keeps two decimals when asked", () => {
    expect(money("5083.2", "EUR", 2)).toBe("EUR 5,083.20");
  });

  it("falls back to EUR", () => {
    expect(money(10, null)).toBe("EUR 10");
  });
});
