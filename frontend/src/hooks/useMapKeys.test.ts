import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { backend } from "../api/services";
import { isMapKeyError, useMapKeys } from "./useMapKeys";

vi.mock("../api/services", () => ({ backend: { mapSettings: vi.fn() } }));
afterEach(() => vi.resetAllMocks());

describe("пул ключей MapGL", () => {
  it("поддерживает одиночный ключ старого backend", async () => {
    vi.mocked(backend.mapSettings).mockResolvedValue({ api_key: "test-only-legacy" });
    const { result } = renderHook(useMapKeys);
    await waitFor(() => expect(result.current.apiKey).toBe("test-only-legacy"));
  });

  it("не пропускает ключи при повторных и запоздалых ошибках одной карты", async () => {
    vi.mocked(backend.mapSettings).mockResolvedValue({
      api_key: "one",
      api_keys: [" one ", "", "one", "two"],
    });
    const { result } = renderHook(useMapKeys);
    await waitFor(() => expect(result.current.apiKey).toBe("one"));
    const rejectFirst = result.current.rejectKey;
    act(() => {
      rejectFirst();
      rejectFirst();
    });
    expect(result.current.apiKey).toBe("two");
    act(() => rejectFirst());
    expect(result.current.apiKey).toBe("two");
    act(() => result.current.rejectKey());
    expect(result.current.apiKey).toBeNull();
    expect(result.current.error).toContain("Все ключи");
    act(() => result.current.rejectKey());
    expect(result.current.apiKey).toBeNull();
    expect(backend.mapSettings).toHaveBeenCalledTimes(1);
  });

  it("показывает ошибку пустого пула и ошибку загрузки без перебора", async () => {
    vi.mocked(backend.mapSettings).mockResolvedValueOnce({ api_key: "", api_keys: [" "] });
    const first = renderHook(useMapKeys);
    await waitFor(() => expect(first.result.current.error).toContain("map.api_keys"));
    first.unmount();
    vi.mocked(backend.mapSettings).mockRejectedValueOnce(new Error("network"));
    const second = renderHook(useMapKeys);
    await waitFor(() => expect(second.result.current.error).toContain("настройки карты"));
    expect(second.result.current.apiKey).toBeNull();
  });

  it("переключается только при ошибках доступа и квоты, не при сбоях WebGL или сети", () => {
    expect(isMapKeyError({ type: "invalidtilekey" })).toBe(true);
    for (const responseStatus of [401, 403, 429]) {
      expect(isMapKeyError({ type: "rasterTileLoadError", responseStatus })).toBe(true);
    }
    expect(isMapKeyError({ type: "rasterTileLoadError", responseStatus: 500 })).toBe(false);
    expect(isMapKeyError({ type: "webglcontextlost" })).toBe(false);
    expect(isMapKeyError({ type: "styleloaderror" })).toBe(false);
  });
});
