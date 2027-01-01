import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const tokens = readFileSync(resolve(HERE, "tokens.css"), "utf8");

interface CustomProperty {
  name: string;
  value: string;
}

const PROPERTY_PATTERN = /(--[a-z0-9-]+)\s*:\s*([^;]+);/gi;

const REQUIRED_TOKENS = [
  "--c-paper",
  "--c-paper-2",
  "--c-paper-3",
  "--c-ink",
  "--c-ink-2",
  "--c-ink-3",
  "--c-rule",
  "--c-stamp",
  "--c-stamp-wash",
  "--c-highlight",
  "--c-band",
  "--c-band-ink",
  "--c-band-muted",
  "--c-band-dim",
  "--c-slat",
  "--c-focus",
  "--c-error",
  "--c-warning",
  "--c-success",
  "--f-display",
  "--f-body",
  "--f-deva",
  "--f-mono",
  "--t-xxl",
  "--t-xl",
  "--t-lg",
  "--t-md",
  "--t-sm",
  "--t-xs",
  "--lh-display",
  "--lh-title",
  "--lh-body",
  "--lh-hindi",
  "--lh-mono",
  "--s-1",
  "--s-2",
  "--s-3",
  "--s-4",
  "--s-5",
  "--s-6",
  "--s-7",
  "--s-8",
  "--s-9",
  "--gutter-margin",
  "--measure",
  "--column-max",
  "--page-pad-x",
  "--s-section-gap",
  "--r-0",
  "--r-1",
  "--r-2",
  "--border-thin",
  "--border-ink",
  "--border-2",
  "--border-red",
  "--dur-fast",
  "--dur-micro",
  "--dur-step",
  "--dur-sign",
  "--ease-out",
  "--ease-inout",
  "--ease-linear",
] as const;

function extractCustomProperties(source: string): CustomProperty[] {
  const found: CustomProperty[] = [];
  const pattern = new RegExp(PROPERTY_PATTERN.source, PROPERTY_PATTERN.flags);
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(source)) !== null) {
    found.push({ name: match[1], value: match[2].trim() });
  }
  return found;
}

describe("design tokens", () => {
  it("matches the recorded snapshot", () => {
    expect(tokens).toMatchSnapshot();
  });

  it("declares every custom property with a non-empty value", () => {
    const declarations = extractCustomProperties(tokens);
    expect(declarations.length).toBeGreaterThan(0);
    for (const { name, value } of declarations) {
      expect(name).toMatch(/^--[a-z0-9-]+$/);
      expect(value, `property ${name} has an empty value`).not.toBe("");
    }
  });

  it("includes every token the spec names", () => {
    const names = new Set(extractCustomProperties(tokens).map((item) => item.name));
    for (const required of REQUIRED_TOKENS) {
      expect(names.has(required), `missing token ${required}`).toBe(true);
    }
  });

  it("does not carry a tracked-caps letter-spacing token", () => {
    const names = new Set(extractCustomProperties(tokens).map((item) => item.name));
    expect(names.has("--t-caps-ls")).toBe(false);
  });

  it("collapses motion durations to 1ms under prefers-reduced-motion", () => {
    const block = tokens.match(
      /@media\s*\(prefers-reduced-motion:\s*reduce\)\s*\{[\s\S]*?\}\s*\}/,
    );
    expect(block, "missing prefers-reduced-motion override block").not.toBeNull();
    const overrides = extractCustomProperties(block![0]);
    const overriddenNames = new Set(overrides.map((item) => item.name));
    for (const duration of ["--dur-fast", "--dur-micro", "--dur-step", "--dur-sign"]) {
      expect(overriddenNames.has(duration), `duration ${duration} not overridden`).toBe(true);
    }
    for (const { name, value } of overrides) {
      expect(value, `${name} should collapse to 1ms under reduced motion`).toBe("1ms");
    }
  });
});
