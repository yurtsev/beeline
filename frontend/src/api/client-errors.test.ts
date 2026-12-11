import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiBlob, apiRequest } from "./client";

afterEach(() => vi.unstubAllGlobals());

describe.each([
  ["JSON", () => apiRequest("/plans")],
  ["blob", () => apiBlob("/reports")],
])("%s error responses", (_name, request) => {
  it.each(["null", "[]", '"unavailable"', '{"detail":[null,{},{"msg":"Ошибка поля"}]}'])(
    "keeps HTTP errors usable for malformed body %s",
    async (body) => {
      vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body, { status: 502 })));

      const error = request();
      await expect(error).rejects.toBeInstanceOf(ApiError);
      await expect(error).rejects.toMatchObject({ status: 502 });
    },
  );

  it("keeps the validation message from valid entries", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response('{"detail":[null,{},{"msg":"Ошибка поля"}]}', { status: 422 }),
        ),
    );
    await expect(request()).rejects.toMatchObject({ status: 422, message: "Ошибка поля" });
  });

  it("preserves the request id when a proxy returns a non-JSON error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("<html>Bad gateway</html>", {
          status: 502,
          headers: { "X-Request-ID": "request-42" },
        }),
      ),
    );
    await expect(request()).rejects.toMatchObject({
      status: 502,
      message: "Backend вернул HTTP 502",
      correlationId: "request-42",
    });
  });
});
