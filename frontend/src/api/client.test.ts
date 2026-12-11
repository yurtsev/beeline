import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiRequest } from "./client";

const fetchMock = vi.fn();

vi.stubGlobal("fetch", fetchMock);

afterEach(() => {
  fetchMock.mockReset();
});

describe("apiRequest", () => {
  it("adds correlation and content-type headers and parses JSON", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );

    const result = await apiRequest<{ ok: boolean }>("/plans", {
      method: "POST",
      body: { region: "vostok" },
    });

    expect(result).toEqual({ ok: true });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url.endsWith("/plans")).toBe(true);
    expect(init.method).toBe("POST");
    expect(init.body).toBe(JSON.stringify({ region: "vostok" }));
    const headers = init.headers as Headers;
    expect(headers.get("X-Correlation-ID")).toBeTruthy();
    expect(headers.get("Content-Type")).toBe("application/json");
  });

  it("returns undefined for 204", async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    await expect(apiRequest("/plans/1/approve", { method: "POST" })).resolves.toBeUndefined();
  });

  it("turns a backend error body into ApiError", async () => {
    fetchMock.mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: "План не найден",
          code: "plan_not_found",
          correlation_id: "trace-1",
          details: { plan_id: "42" },
        }),
        { status: 404, headers: { "content-type": "application/json" } },
      ),
    );

    await expect(apiRequest("/plans/42")).rejects.toMatchObject<ApiError>({
      name: "ApiError",
      status: 404,
      message: "План не найден",
      code: "plan_not_found",
      correlationId: "trace-1",
      details: { plan_id: "42" },
    });
  });

  it("joins validation detail messages", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ detail: [{ msg: "files required" }, { msg: "bad region" }] }), {
        status: 422,
        headers: { "content-type": "application/json" },
      }),
    );

    await expect(apiRequest("/planning/initial")).rejects.toThrow("files required; bad region");
  });
});
