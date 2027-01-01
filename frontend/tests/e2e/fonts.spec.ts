import { test, expect } from "@playwright/test";

const HINDI_TEXT = "नमस्ते दुनिया";

interface ObservedFace {
  family: string;
  weight: string;
  style: string;
  status: string;
}

const EXPECTED_FACES: ReadonlyArray<Omit<ObservedFace, "status">> = [
  { family: "Fraunces", weight: "100 900", style: "normal" },
  { family: "Fraunces", weight: "100 900", style: "italic" },
  { family: "Noto Serif Devanagari", weight: "100 900", style: "normal" },
  { family: "IBM Plex Mono", weight: "400", style: "normal" },
  { family: "IBM Plex Mono", weight: "500", style: "normal" },
];

test.describe("self-hosted fonts", () => {
  test("each @font-face is present in document.fonts with status loaded", async ({ page }) => {
    await page.goto("/");

    const faces: ObservedFace[] = await page.evaluate(async (hindi) => {
      await Promise.all([
        document.fonts.load('1em "Fraunces"'),
        document.fonts.load('italic 1em "Fraunces"'),
        document.fonts.load(`1em "Noto Serif Devanagari"`, hindi),
        document.fonts.load('400 1em "IBM Plex Mono"'),
        document.fonts.load('500 1em "IBM Plex Mono"'),
      ]);
      await document.fonts.ready;
      return Array.from(document.fonts).map((face) => ({
        family: face.family,
        weight: face.weight,
        style: face.style,
        status: face.status,
      }));
    }, HINDI_TEXT);

    for (const want of EXPECTED_FACES) {
      const match = faces.find(
        (face) =>
          face.family === want.family &&
          face.weight === want.weight &&
          face.style === want.style,
      );
      expect(
        match,
        `no FontFace for ${want.family} ${want.weight} ${want.style}`,
      ).toBeDefined();
      expect(
        match!.status,
        `${want.family} ${want.weight} ${want.style} did not reach status 'loaded'`,
      ).toBe("loaded");
    }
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
