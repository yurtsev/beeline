import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BusinessTimeProvider, businessNow, useBusinessTime } from "./useBusinessTime";

afterEach(() => vi.useRealTimers());

describe("время песочницы", () => {
  it("использует дату сценария вместо календаря компьютера", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-11T20:00:00Z"));
    expect(businessNow("2026-09-25T08:15:00")).toEqual({
      date: "2026-09-25",
      minutes: 495,
    });
    expect(businessNow()).toEqual({ date: "2026-12-11", minutes: 1380 });
  });

  it("передаёт одинаковые часы всем экранам внутри песочницы", () => {
    const { result } = renderHook(() => businessNow(useBusinessTime()), {
      wrapper: ({ children }) => (
        <BusinessTimeProvider simulationAt="2026-09-25T09:30:00">{children}</BusinessTimeProvider>
      ),
    });
    expect(result.current).toEqual({ date: "2026-09-25", minutes: 570 });
  });
});
