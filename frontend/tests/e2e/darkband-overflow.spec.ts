import { test, expect } from "@playwright/test";

test.use({
  launchOptions: { ignoreDefaultArgs: ["--hide-scrollbars"] },
});

for (const viewport of [
  { label: "1440", width: 1440, height: 900 },
  { label: "390", width: 390, height: 844 },
]) {
  test(`at ${viewport.label} with visible scrollbars the page has no horizontal overflow`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.goto("/");
    await page.addStyleTag({
      content:
        "html, body { overflow-y: scroll !important; } ::-webkit-scrollbar { width: 15px; background: transparent; } ::-webkit-scrollbar-thumb { background: #888; }",
    });
    await page.evaluate(() => document.fonts.ready);

    const widths = await page.evaluate(() => {
      const root = document.documentElement;
      const body = document.body;
      const darkband = document.querySelector(
        "[data-testid='darkband']",
      ) as HTMLElement | null;
      return {
        rootScrollWidth: root.scrollWidth,
        rootClientWidth: root.clientWidth,
        bodyScrollWidth: body.scrollWidth,
        bodyClientWidth: body.clientWidth,
        darkbandRight: darkband?.getBoundingClientRect().right ?? 0,
      };
    });

    expect(widths.rootScrollWidth).toBe(widths.rootClientWidth);
    expect(widths.bodyScrollWidth).toBeLessThanOrEqual(widths.bodyClientWidth);
    expect(widths.darkbandRight).toBeLessThanOrEqual(widths.rootClientWidth + 0.5);
  });
}
