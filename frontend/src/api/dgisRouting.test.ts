import { describe, expect, it } from "vitest";

import { isKeyProblem, RoutingHttpError } from "./dgisRouting";

describe("isKeyProblem", () => {
  it("treats rejected key and quota responses as key problems", () => {
    for (const status of [401, 403, 429]) {
      expect(isKeyProblem(new RoutingHttpError(status))).toBe(true);
    }
  });

  it("does not stop the whole route for a server or transport error", () => {
    expect(isKeyProblem(new RoutingHttpError(500))).toBe(false);
    expect(isKeyProblem(new Error("network"))).toBe(false);
    expect(isKeyProblem(undefined)).toBe(false);
  });
});
