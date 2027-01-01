import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const base = readFileSync(resolve(HERE, "base.css"), "utf8");

const REQUIRED_TOKEN_REFS = [
  "--c-paper",
  "--c-ink",
  "--f-body",
  "--f-display",
  "--f-deva",
  "--f-mono",
  "--t-md",
  "--t-xxl",
  "--t-xl",
  "--t-lg",
  "--lh-body",
  "--lh-display",
  "--lh-title",
  "--page-pad-x",
  "--column-max",
  "--measure",
] as const;

describe("global base styles", () => {
  it("does not hard-code hex colours", () => {
    const hex = base.match(/#[0-9A-Fa-f]{3,8}\b/g) ?? [];
    expect(hex, `base.css must not contain literal hex colours, found: ${hex.join(", ")}`).toEqual([]);
  });

  it("does not hard-code px font sizes", () => {
    const pxSizes = base.match(/font-size\s*:\s*[^;]*?\d+(\.\d+)?px/g) ?? [];
    expect(pxSizes, `base.css must draw font sizes from tokens, found: ${pxSizes.join(", ")}`).toEqual([]);
  });

  it("references every token the task needs", () => {
    for (const token of REQUIRED_TOKEN_REFS) {
      expect(base.includes(`var(${token})`), `base.css should reference ${token}`).toBe(true);
    }
  });

  it("styles the paper background on html and body", () => {
    expect(base).toMatch(/html[^{]*\{[^}]*background\s*:\s*var\(--c-paper\)/s);
    expect(base).toMatch(/body[^{]*\{[^}]*background\s*:\s*var\(--c-paper\)/s);
  });
});
