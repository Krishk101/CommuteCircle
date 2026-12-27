import { describe, expect, it } from "vitest";
import { dayKey, formatChatDay } from "./format";

describe("chat date helpers", () => {
  it("groups messages by calendar day", () => {
    expect(dayKey("2026-12-27T09:00:00")).toBe("2026-11-27");
    expect(dayKey("2026-12-27T23:30:00")).toBe("2026-11-27");
    expect(dayKey("2026-12-28T00:10:00")).toBe("2026-11-28");
  });

  it("labels today, yesterday and older dates", () => {
    const now = new Date(2026, 11, 27, 15, 0);
    expect(formatChatDay(new Date(2026, 11, 27, 9, 0).toISOString(), now)).toBe("Today");
    expect(formatChatDay(new Date(2026, 11, 26, 23, 0).toISOString(), now)).toBe("Yesterday");
    expect(formatChatDay(new Date(2026, 10, 2, 10, 0).toISOString(), now)).toBe("2 Nov");
    expect(formatChatDay(new Date(2025, 5, 1, 10, 0).toISOString(), now)).toContain("2025");
  });
});
