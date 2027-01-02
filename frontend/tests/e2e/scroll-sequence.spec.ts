import { test, expect, type Page } from "@playwright/test";

async function stepTickCurrent(page: Page): Promise<string> {
  return await page.evaluate(
    () =>
      document
        .querySelector("[data-testid='steptick']")
        ?.getAttribute("data-step-current") ?? "",
  );
}

test.describe("ScrollSequence", () => {
  test("anchor links scroll to each step on click", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 800 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    for (const n of [1, 2, 3, 4, 5]) {
      await page
        .locator(`[data-testid='steptick'] a[href='#step-0${n}']`)
        .click();
      await page.waitForTimeout(400);
      const rect = await page.evaluate((n) => {
        const el = document.getElementById(`step-0${n}`);
        return el?.getBoundingClientRect() ?? null;
      }, n);
      expect(rect).not.toBeNull();
      expect(rect!.top).toBeGreaterThanOrEqual(-5);
      expect(rect!.top).toBeLessThan(800);
    }
  });

  test("step links focus with Tab and activate with Enter", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 800 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    const link = page.locator("[data-testid='steptick'] a").nth(2);
    await link.focus();
    const focused = await page.evaluate(
      () =>
        document.activeElement
          ? (document.activeElement as HTMLElement).getAttribute("href")
          : null,
    );
    expect(focused).toBe("#step-03");
    await page.keyboard.press("Enter");
    await page.waitForTimeout(400);
    const rect = await page.evaluate(() =>
      document.getElementById("step-03")?.getBoundingClientRect(),
    );
    expect(rect!.top).toBeGreaterThanOrEqual(-5);
    expect(rect!.top).toBeLessThan(800);
  });

  test("the StepTick's current marker changes as the reader scrolls freely, without scroll hijacking", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 800 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() =>
      document
        .getElementById("step-01")
        ?.scrollIntoView({ block: "center", behavior: "instant" as ScrollBehavior }),
    );
    await page.waitForTimeout(500);
    expect(await stepTickCurrent(page)).toBe("1");

    await page.evaluate(() =>
      document
        .getElementById("step-03")
        ?.scrollIntoView({ block: "center", behavior: "instant" as ScrollBehavior }),
    );
    await page.waitForTimeout(500);
    expect(await stepTickCurrent(page)).toBe("3");

    await page.evaluate(() =>
      document
        .getElementById("step-05")
        ?.scrollIntoView({ block: "center", behavior: "instant" as ScrollBehavior }),
    );
    await page.waitForTimeout(500);
    expect(await stepTickCurrent(page)).toBe("5");

    const manual = await page.evaluate(() => {
      const before = window.scrollY;
      window.scrollTo(0, before - 400);
      return { requested: before - 400, actual: window.scrollY };
    });
    expect(manual.actual).toBe(manual.requested);
  });

  test("step 3's live line animation fires only when the line is fully visible", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 800 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(200);
    const initialPhase = await page.evaluate(
      () =>
        document
          .querySelector("[data-testid='step-3-live']")
          ?.getAttribute("data-phase") ?? "",
    );
    expect(initialPhase).toBe("before");

    await page.evaluate(() =>
      document
        .getElementById("step-03")
        ?.scrollIntoView({ block: "center" }),
    );
    await expect
      .poll(
        async () =>
          await page.evaluate(
            () =>
              document
                .querySelector("[data-testid='step-3-live']")
                ?.getAttribute("data-phase") ?? "",
          ),
        { timeout: 4000 },
      )
      .toBe("hold");
  });

  test("the after-state token block fills its reserved width and centres the token (no wide gap after the token)", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => {
      document
        .querySelector("[data-testid='darkband']")
        ?.scrollIntoView({ block: "center" });
    });
    await page.waitForFunction(
      () =>
        document
          .querySelector("[data-testid='darkband-live']")
          ?.getAttribute("data-phase") === "hold",
      null,
      { timeout: 4000 },
    );
    const measurements = await page.evaluate(() => {
      const identifier = document.querySelector(
        "[data-testid='darkband-live'] .live-identifier",
      ) as HTMLElement | null;
      if (!identifier) return null;
      const after = identifier.querySelector(
        "[data-variant='after']",
      ) as HTMLElement;
      const widest = identifier.querySelector(
        ".live-identifier-widest",
      ) as HTMLElement;
      return {
        afterWidth: after.getBoundingClientRect().width,
        widestWidth: widest.getBoundingClientRect().width,
        textAlign: window.getComputedStyle(after).textAlign,
      };
    });
    expect(measurements).not.toBeNull();
    expect(measurements!.afterWidth).toBeGreaterThanOrEqual(
      measurements!.widestWidth - 0.5,
    );
    expect(measurements!.textAlign).toBe("center");
  });
});
