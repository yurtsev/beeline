import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { backend } from "../api/services";
import { MapPanel } from "./MapPanel";

type TestEvent = { type: string; responseStatus?: number };

class TestMap {
  static instances: TestMap[] = [];
  readonly handlers = new Map<string, Set<(event: TestEvent) => void>>();
  readonly destroy = vi.fn();

  constructor(
    _container: HTMLElement,
    readonly options: { key: string },
  ) {
    TestMap.instances.push(this);
  }
  on(name: string, handler: (event: TestEvent) => void) {
    if (!this.handlers.has(name)) this.handlers.set(name, new Set());
    this.handlers.get(name)?.add(handler);
  }
  off(name: string, handler: (event: TestEvent) => void) {
    this.handlers.get(name)?.delete(handler);
  }
  emit(name: string, event: TestEvent) {
    this.handlers.get(name)?.forEach((handler) => handler(event));
  }
}

vi.mock("@2gis/mapgl", () => ({ load: async () => ({ Map: TestMap }) }));
vi.mock("../api/services", () => ({ backend: { mapSettings: vi.fn() } }));

beforeEach(() => {
  TestMap.instances = [];
  vi.mocked(backend.mapSettings).mockResolvedValue({ api_key: "one", api_keys: ["one", "two"] });
});
afterEach(() => vi.resetAllMocks());

function renderMap() {
  return render(
    <MapPanel
      requests={[]}
      engineers={[]}
      routes={{ plan_id: "test", revision: "test", status: "approved", routes: [] }}
      detailedRoute={null}
      selectedRequestId={null}
      selectedEngineerId={null}
      routeLoading={false}
      onSelectRequest={() => {}}
    />,
  );
}

describe("переключение ключей карты", () => {
  it("уничтожает отклонённую карту и открывает следующую, не зацикливается", async () => {
    const view = renderMap();
    await waitFor(() => expect(TestMap.instances).toHaveLength(1));
    const first = TestMap.instances[0];
    act(() => {
      first.emit("idle", { type: "idle" });
      first.emit("error", { type: "invalidtilekey" });
      first.emit("error", { type: "invalidtilekey" });
    });
    await waitFor(() => expect(TestMap.instances).toHaveLength(2));
    expect(first.destroy).toHaveBeenCalledTimes(1);
    const second = TestMap.instances[1];
    expect(second.options.key).toBe("two");
    act(() => first.emit("error", { type: "invalidtilekey" }));
    expect(TestMap.instances).toHaveLength(2);
    act(() => second.emit("error", { type: "rasterTileLoadError", responseStatus: 429 }));
    await screen.findByText(/Все ключи карты/);
    expect(TestMap.instances).toHaveLength(2);
    expect(second.destroy).toHaveBeenCalledTimes(1);
    view.unmount();
    expect(second.destroy).toHaveBeenCalledTimes(1);
  });

  it("не расходует следующий ключ при потере WebGL-контекста", async () => {
    const view = renderMap();
    await waitFor(() => expect(TestMap.instances).toHaveLength(1));
    act(() => TestMap.instances[0].emit("error", { type: "webglcontextlost" }));
    await screen.findByText(/Проверьте подключение и поддержку WebGL/);
    expect(TestMap.instances).toHaveLength(1);
    view.unmount();
  });
});
