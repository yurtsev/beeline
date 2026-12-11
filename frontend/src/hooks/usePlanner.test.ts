import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { backend } from "../api/services";
import type { BackendPlanDetail, BackendPlanSummary } from "../api/types";
import { usePlanner } from "./usePlanner";

vi.mock("../api/services", () => ({
  backend: { ping: vi.fn(), plans: vi.fn(), plan: vi.fn() },
}));

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: Error) => void;
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise;
    reject = rejectPromise;
  });
  return { promise, resolve, reject };
}

function planFixture(region: BackendPlanSummary["region"]) {
  const summary: BackendPlanSummary = {
    id: `plan-${region}`,
    region,
    planning_date: "2026-12-11",
    kind: "initial",
    strategy: "lns",
    approval_status: "approved",
    created_at: "2026-12-11T07:00:00Z",
    approved_at: "2026-12-11T07:01:00Z",
    rejected_at: null,
    approval_deadline: null,
    based_on_plan_id: null,
    triggered_by_event_id: null,
    is_current: true,
    assigned_requests_count: 0,
    unassigned_requests_count: 0,
    engineers_used_count: 0,
    total_mileage_km: "0",
  };
  const plan: BackendPlanDetail = {
    ...summary,
    can_approve: false,
    can_reject: false,
    calculation_cutoff_at: summary.created_at,
    metrics: {
      assigned_requests_count: 0,
      unassigned_requests_count: 0,
      engineers_used_count: 0,
      available_engineers_count: 0,
      total_mileage_km: "0",
      total_work_minutes: 0,
      total_travel_minutes: 0,
      average_workload_without_travel: "0",
      average_workload_with_travel: "0",
      average_used_workload_without_travel: "0",
      average_used_workload_with_travel: "0",
      min_workload_with_travel: "0",
      max_workload_with_travel: "0",
    },
    request_groups: [],
    engineers: [],
    diff: null,
  };
  return { summary, plan };
}

beforeEach(() => {
  vi.stubEnv("VITE_DEMO_MODE", "false");
  vi.mocked(backend.ping).mockResolvedValue({ ping: "pong" });
  vi.mocked(backend.plans).mockResolvedValue([]);
});

afterEach(() => {
  vi.resetAllMocks();
  vi.unstubAllEnvs();
  vi.useRealTimers();
});

async function readyPlanner() {
  const hook = renderHook(() => usePlanner());
  await waitFor(() => expect(hook.result.current.loading).toBe(false));
  return hook;
}

describe("usePlanner loading", () => {
  it("loads the current backend plan and adapts its metrics", async () => {
    const { summary, plan } = planFixture("yugo_vostok");
    vi.mocked(backend.plans).mockResolvedValue([summary]);
    vi.mocked(backend.plan).mockResolvedValue(plan);

    const { result } = await readyPlanner();

    expect(result.current.error).toBeNull();
    expect(result.current.source).toBe("api");
    expect(result.current.data.activePlanId).toBe(summary.id);
    expect(result.current.data.planningDate).toBe(summary.planning_date);
    expect(result.current.data.plans[0]).toMatchObject({ id: summary.id, status: "approved" });
    expect(result.current.data.metrics).toMatchObject({ coverage_percent: 0, distance_meters: 0 });
  });

  it("shows an empty API workspace rather than demo data when there are no plans", async () => {
    const { result } = await readyPlanner();

    expect(result.current.source).toBe("api");
    expect(result.current.data.requests).toEqual([]);
    expect(result.current.data.activePlanId).toBe("");
  });

  it("does not let an older context response overwrite the selected region", async () => {
    const { result } = await readyPlanner();
    const old = deferred<BackendPlanSummary[]>();
    vi.mocked(backend.plans).mockReturnValueOnce(old.promise).mockResolvedValueOnce([]);

    let first!: Promise<void>;
    await act(async () => {
      first = result.current.changeContext("vostok", "");
      await result.current.changeContext("yugotsentr", "");
    });
    expect(result.current.data.scenarioId).toBe("yugotsentr");

    await act(async () => {
      old.resolve([]);
      await first;
    });
    expect(result.current.data.scenarioId).toBe("yugotsentr");
  });

  it("keeps loading until the latest context request has finished", async () => {
    const { result } = await readyPlanner();
    const old = deferred<BackendPlanSummary[]>();
    const latest = deferred<BackendPlanSummary[]>();
    vi.mocked(backend.plans).mockReturnValueOnce(old.promise).mockReturnValueOnce(latest.promise);

    let first!: Promise<void>;
    let second!: Promise<void>;
    act(() => {
      first = result.current.changeContext("vostok", "");
      second = result.current.changeContext("yugotsentr", "");
    });
    await act(async () => {
      old.resolve([]);
      await first;
    });
    expect(result.current.loading).toBe(true);

    await act(async () => {
      latest.resolve([]);
      await second;
    });
    expect(result.current.loading).toBe(false);
  });

  it("ignores a stale successful plan response after switching regions", async () => {
    const { result } = await readyPlanner();
    const previous = planFixture("vostok");
    const latest = planFixture("yugotsentr");
    const old = deferred<BackendPlanDetail>();
    vi.mocked(backend.plans)
      .mockResolvedValueOnce([previous.summary])
      .mockResolvedValueOnce([latest.summary]);
    vi.mocked(backend.plan).mockReturnValueOnce(old.promise).mockResolvedValueOnce(latest.plan);

    let first!: Promise<void>;
    act(() => {
      first = result.current.changeContext("vostok", previous.summary.planning_date);
    });
    await waitFor(() => expect(backend.plan).toHaveBeenCalledWith(previous.summary.id));
    await act(async () => {
      await result.current.changeContext("yugotsentr", latest.summary.planning_date);
    });

    await act(async () => {
      old.resolve(previous.plan);
      await first;
    });
    expect(result.current.data.scenarioId).toBe("yugotsentr");
    expect(result.current.data.activePlanId).toBe(latest.summary.id);
  });

  it("ignores an obsolete context failure", async () => {
    const { result } = await readyPlanner();
    const old = deferred<BackendPlanSummary[]>();
    vi.mocked(backend.plans).mockReturnValueOnce(old.promise).mockResolvedValueOnce([]);

    let first!: Promise<void>;
    await act(async () => {
      first = result.current.changeContext("vostok", "");
      await result.current.changeContext("yugotsentr", "");
    });
    const currentError = result.current.error;
    const currentNotice = result.current.notice;
    await act(async () => {
      old.reject(new Error("obsolete failure"));
      await first;
    });

    expect(result.current.error).toBe(currentError);
    expect(result.current.notice).toBe(currentNotice);
  });

  it("does not start loading plans after unmount while ping is pending", async () => {
    const ping = deferred<{ ping: string }>();
    vi.mocked(backend.ping).mockReturnValue(ping.promise);
    const { unmount } = renderHook(() => usePlanner());
    unmount();

    await act(async () => {
      ping.resolve({ ping: "pong" });
    });
    expect(backend.plans).not.toHaveBeenCalled();
  });

  it("clears the notice timer on unmount", async () => {
    const { result, unmount } = await readyPlanner();
    vi.useFakeTimers();
    act(() => result.current.showNotice("Готово"));
    expect(vi.getTimerCount()).toBe(1);

    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("does not fall back to demo data when the backend is unavailable in strict mode", async () => {
    vi.useFakeTimers();
    vi.mocked(backend.ping).mockRejectedValue(new Error("offline"));
    const { result } = renderHook(() => usePlanner());

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });

    expect(backend.ping).toHaveBeenCalledTimes(5);
    expect(result.current.loading).toBe(false);
    expect(result.current.source).toBe("api");
    expect(result.current.data.requests).toEqual([]);
    expect(result.current.error).toContain("Backend недоступен");
  });

  it("stops the startup retry timer on unmount", async () => {
    vi.useFakeTimers();
    vi.mocked(backend.ping).mockRejectedValue(new Error("offline"));
    const { unmount } = renderHook(() => usePlanner());
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(vi.getTimerCount()).toBe(1);

    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });
});
