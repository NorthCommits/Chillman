import { test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const OUT_DIR = resolve(HERE, "..", "..", "test-results", "screenshots");

const ROUTES: ReadonlyArray<{ slug: string; url: string }> = [
  { slug: "home", url: "/" },
  { slug: "scoreboard", url: "/scoreboard" },
];

const BREAKPOINTS = [
  { label: "1440", width: 1440, height: 900 },
  { label: "768", width: 768, height: 1024 },
  { label: "390", width: 390, height: 844 },
] as const;

test.beforeAll(() => {
  mkdirSync(OUT_DIR, { recursive: true });
});

for (const route of ROUTES) {
  for (const breakpoint of BREAKPOINTS) {
    test(`screenshot ${route.slug} at ${breakpoint.label}`, async ({ page }) => {
      await page.setViewportSize({ width: breakpoint.width, height: breakpoint.height });
      await page.goto(route.url);
      await page.evaluate(() => document.fonts.ready);
      await page.waitForLoadState("networkidle");
      await page.screenshot({
        path: resolve(OUT_DIR, `${route.slug}-${breakpoint.label}.png`),
        fullPage: true,
      });
    });
  }
}

for (const breakpoint of BREAKPOINTS) {
  test(`screenshot home after Run at ${breakpoint.label}`, async ({ page }) => {
    await page.route("**/v1/playground/run", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          masked_text: "My PAN is <PAN_1>",
          detections: [
            { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
          ],
          reply_masked: "I noticed <PAN_1>.",
          reply_restored: "I noticed ABCPE1234F.",
          model_error: null,
        }),
      });
    });
    await page.setViewportSize({ width: breakpoint.width, height: breakpoint.height });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await page.getByRole("button", { name: /^run$/i }).click();
    await page.getByText("I noticed ABCPE1234F.").waitFor();
    await page.screenshot({
      path: resolve(OUT_DIR, `home-after-run-${breakpoint.label}.png`),
      fullPage: true,
    });
  });

  test(`screenshot home Hindi after Run at ${breakpoint.label}`, async ({ page }) => {
    const text = "मेरा फोन 9876543210 है";
    const chars = Array.from(text);
    const start = chars.indexOf("9");
    const end = start + 10;
    await page.route("**/v1/playground/run", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          masked_text: "मेरा फोन <PHONE_1> है",
          detections: [
            { identifier_type: "PHONE", start, end, token: "<PHONE_1>" },
          ],
          reply_masked: "ठीक है, मैं <PHONE_1> नोट कर लेता हूँ।",
          reply_restored: "ठीक है, मैं 9876543210 नोट कर लेता हूँ।",
          model_error: null,
        }),
      });
    });
    await page.setViewportSize({ width: breakpoint.width, height: breakpoint.height });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await page.getByRole("textbox").fill(text);
    await page.getByRole("button", { name: /^run$/i }).click();
    await page.getByText("ठीक है, मैं 9876543210 नोट कर लेता हूँ।").waitFor();
    await page.screenshot({
      path: resolve(OUT_DIR, `home-hindi-after-run-${breakpoint.label}.png`),
      fullPage: true,
    });
  });

  test(`screenshot home no identifiers at ${breakpoint.label}`, async ({ page }) => {
    await page.route("**/v1/playground/run", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          masked_text: "Hello world",
          detections: [],
          reply_masked: "Hello to you too.",
          reply_restored: "Hello to you too.",
          model_error: null,
        }),
      });
    });
    await page.setViewportSize({ width: breakpoint.width, height: breakpoint.height });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    const textarea = page.getByRole("textbox");
    await textarea.fill("Hello world");
    await page.getByRole("button", { name: /^run$/i }).click();
    await page.getByText("Hello to you too.").waitFor();
    await page.screenshot({
      path: resolve(OUT_DIR, `home-no-identifiers-${breakpoint.label}.png`),
      fullPage: true,
    });
  });
}
