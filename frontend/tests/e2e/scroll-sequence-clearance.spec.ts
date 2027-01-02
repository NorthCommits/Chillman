import { test, expect } from "@playwright/test";

for (const viewport of [
  { label: "1440x800", width: 1440, height: 800 },
  { label: "390x700", width: 390, height: 700 },
]) {
  test.describe(`after clicking a step link the heading sits fully below the sticky StepTick at ${viewport.label}`, () => {
    for (const n of [1, 2, 3, 4, 5]) {
      test(`step ${n}`, async ({ page }) => {
        await page.setViewportSize({
          width: viewport.width,
          height: viewport.height,
        });
        await page.goto("/");
        await page.evaluate(() => document.fonts.ready);
        await page
          .locator(`[data-testid='steptick'] a[href='#step-0${n}']`)
          .click();
        await page.waitForTimeout(500);
        const positions = await page.evaluate((n) => {
          const tick = document.querySelector(
            "[data-testid='steptick']",
          ) as HTMLElement;
          const heading = document.getElementById(
            `step-0${n}-heading`,
          ) as HTMLElement;
          const tickRect = tick.getBoundingClientRect();
          const headingRect = heading.getBoundingClientRect();
          return {
            tickTop: tickRect.top,
            tickBottom: tickRect.bottom,
            headingTop: headingRect.top,
            headingBottom: headingRect.bottom,
          };
        }, n);
        expect(positions.headingTop).toBeGreaterThanOrEqual(
          positions.tickBottom,
        );
        expect(positions.headingBottom).toBeGreaterThan(positions.tickBottom);
      });
    }
  });
}
