import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = resolve(HERE, "../..");
const INDEX_HTML = readFileSync(resolve(FRONTEND_ROOT, "index.html"), "utf8");
const MAIN_TSX = readFileSync(resolve(FRONTEND_ROOT, "src/main.tsx"), "utf8");

describe("index.html document basics", () => {
  it("sets the document language to English", () => {
    expect(INDEX_HTML).toMatch(/<html[^>]*\blang="en"/);
  });

  it("sets the project's title", () => {
    expect(INDEX_HTML).toContain(
      "<title>Chilman — A screen between your customers' data and the model</title>",
    );
  });

  it("declares a non-empty meta description", () => {
    const match = INDEX_HTML.match(/<meta\s+name="description"\s+content="([^"]+)"\s*\/?>/);
    expect(match, "no meta description tag").not.toBeNull();
    expect(match![1].trim().length).toBeGreaterThan(0);
  });
});

describe("main.tsx entry", () => {
  it("imports the tokens stylesheet first and the base stylesheet right after", () => {
    const importLines = MAIN_TSX
      .split(/\r?\n/)
      .filter((line) => line.trim().startsWith("import"));
    expect(importLines[0]).toMatch(/\.\/styles\/tokens\.css/);
    expect(importLines[1]).toMatch(/\.\/styles\/base\.css/);
  });
});
