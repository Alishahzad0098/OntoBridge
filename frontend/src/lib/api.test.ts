import { afterEach, describe, expect, it, vi } from "vitest";
import { accept, api, jobLabel } from "./api";
afterEach(() => vi.unstubAllGlobals());
describe("console API", () => {
  it("includes upload extensions and preserves duplicate status", () => {
    expect(accept.split(",")).toHaveLength(12);
    expect(jobLabel("duplicate")).toBe("Duplicate");
  });
  it("serializes settings and scopes requests to same origin", async () => {
    const fn = vi.fn().mockResolvedValue(new Response('{"ok":true}'));
    vi.stubGlobal("fetch", fn);
    await api("/workspaces/abc/settings", "PUT", { record_limit: 2 });
    expect(fn).toHaveBeenCalledWith(
      "/api/workspaces/abc/settings",
      expect.objectContaining({
        method: "PUT",
        credentials: "same-origin",
        body: '{"record_limit":2}',
      }),
    );
  });
  it("propagates server error details", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response('{"detail":"Unknown table"}', { status: 422 }),
        ),
    );
    await expect(api("/x")).rejects.toThrow("Unknown table");
  });
  it("handles empty deletion responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(null, { status: 204 })),
    );
    expect(await api("/x", "DELETE")).toBeUndefined();
  });
});
