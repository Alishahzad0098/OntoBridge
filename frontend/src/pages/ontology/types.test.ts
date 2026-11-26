import { describe, expect, it } from "vitest";
import { editable, versionName, type Version } from "./types";
describe("ontology lifecycle labels", () => {
  it("labels the initial immutable version", () => {
    const v = { number: 0, status: "published" } as Version;
    expect(versionName(v)).toBe("ontology_v0");
    expect(editable(v)).toBe(false);
  });
  it("allows review only of drafts and candidates", () => {
    for (const status of ["draft", "candidate"])
      expect(editable({ status } as Version)).toBe(true);
    for (const status of ["queued", "building", "failed"])
      expect(editable({ status } as Version)).toBe(false);
  });
});
