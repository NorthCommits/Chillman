import { test, expect } from "@playwright/test";

const HINDI_TEXT = "नमस्ते दुनिया";

test.describe("self-hosted fonts", () => {
  test("Fraunces, Noto Serif Devanagari and IBM Plex Mono load", async ({ page }) => {
    await page.goto("/");

    const checks = await page.evaluate(async () => {
      await Promise.all([
        document.fonts.load('1em "Fraunces"'),
        document.fonts.load('1em "Noto Serif Devanagari"'),
        document.fonts.load('400 1em "IBM Plex Mono"'),
        document.fonts.load('500 1em "IBM Plex Mono"'),
      ]);
      await document.fonts.ready;
      return {
        fraunces: document.fonts.check('1em "Fraunces"'),
        deva: document.fonts.check('1em "Noto Serif Devanagari"'),
        mono500: document.fonts.check('500 1em "IBM Plex Mono"'),
        mono400: document.fonts.check('400 1em "IBM Plex Mono"'),
      };
    });

    expect(checks.fraunces, "Fraunces must be loaded").toBe(true);
    expect(checks.deva, "Noto Serif Devanagari must be loaded").toBe(true);
    expect(checks.mono500, "IBM Plex Mono 500 must be loaded").toBe(true);
    expect(checks.mono400, "IBM Plex Mono 400 must be loaded").toBe(true);
  });

  test("an H1 using --f-display resolves to Fraunces", async ({ page }) => {
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);

    await page.evaluate(() => {
      const heading = document.createElement("h1");
      heading.id = "font-probe-display";
      heading.textContent = "Chilman";
      heading.style.fontFamily = "var(--f-display)";
      document.body.appendChild(heading);
    });

    const family = await page
      .locator("#font-probe-display")
      .evaluate((node) => getComputedStyle(node).fontFamily);

    expect(family).toMatch(/Fraunces/);
    expect(family).not.toMatch(/^Georgia/);
  });

  test("Hindi text renders with Noto Serif Devanagari", async ({ page }) => {
    await page.goto("/");

    const result = await page.evaluate(async (text) => {
      await document.fonts.load(`1em "Noto Serif Devanagari"`, text);
      await document.fonts.ready;

      const probe = document.createElement("p");
      probe.id = "font-probe-deva";
      probe.lang = "hi";
      probe.textContent = text;
      probe.style.fontFamily = "var(--f-deva)";
      probe.style.fontSize = "24px";
      probe.style.margin = "0";
      document.body.appendChild(probe);

      return {
        family: getComputedStyle(probe).fontFamily,
        width: probe.getBoundingClientRect().width,
        devaCoversHindi: document.fonts.check(`1em "Noto Serif Devanagari"`, text),
      };
    }, HINDI_TEXT);

    expect(result.family).toMatch(/Noto Serif Devanagari/);
    expect(result.width).toBeGreaterThan(0);
    expect(result.devaCoversHindi, "Noto Serif Devanagari must cover the Hindi text").toBe(true);
  });

  test("index.html preloads Fraunces and IBM Plex Mono 500", async ({ page }) => {
    await page.goto("/");

    const preloads = await page.$$eval(
      'link[rel="preload"][as="font"]',
      (nodes) =>
        nodes.map((node) => ({
          href: node.getAttribute("href") ?? "",
          type: node.getAttribute("type") ?? "",
          crossorigin: node.getAttribute("crossorigin"),
        })),
    );

    const fraunces = preloads.find((entry) => /fraunces/i.test(entry.href));
    const plexMono500 = preloads.find((entry) => /plex-mono.*500/i.test(entry.href));

    expect(fraunces, "expected a preload for Fraunces").toBeDefined();
    expect(fraunces!.type).toBe("font/woff2");
    expect(fraunces!.crossorigin).not.toBeNull();

    expect(plexMono500, "expected a preload for IBM Plex Mono 500").toBeDefined();
    expect(plexMono500!.type).toBe("font/woff2");
    expect(plexMono500!.crossorigin).not.toBeNull();
  });
});
