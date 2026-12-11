import { afterEach, describe, expect, it, vi } from "vitest";
import { backend } from "./services";

afterEach(() => vi.unstubAllGlobals());

describe("настройки карты", () => {
  it("получает публичный ключ из backend вместо переменных сборки", async () => {
    const fetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          api_key: "test-only-public-map",
          api_keys: ["test-only-public-map", "test-only-fallback"],
        }),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        },
      ),
    );
    vi.stubGlobal("fetch", fetch);
    await expect(backend.mapSettings()).resolves.toEqual({
      api_key: "test-only-public-map",
      api_keys: ["test-only-public-map", "test-only-fallback"],
    });
    expect(fetch).toHaveBeenCalledWith(
      "/api/map/config",
      expect.objectContaining({ credentials: "include" }),
    );
  });
});
