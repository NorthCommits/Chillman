import { test, expect, type Page } from "@playwright/test";

async function currentPhase(page: Page): Promise<string> {
  return await page.evaluate(() => {
    const live = document.querySelector(
      "[data-testid='darkband-live']",
    ) as HTMLElement | null;
    return live?.dataset.phase ?? "";
  });
}

async function liveLineBox(
  page: Page,
): Promise<{ width: number; height: number; top: number; left: number }> {
  return await page.evaluate(() => {
    const live = document.querySelector(
      "[data-testid='darkband-live']",
    ) as HTMLElement | null;
    const rect = live?.getBoundingClientRect();
    return {
      width: rect?.width ?? 0,
      height: rect?.height ?? 0,
      top: rect?.top ?? 0,
      left: rect?.left ?? 0,
    };
  });
}

test.describe("DarkBand signature animation", () => {
  test("waits for the band to scroll into view before cycling before -> passing -> after -> hold", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 420 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(250);
    expect(await currentPhase(page)).toBe("hold");

    await page.evaluate(() => {
      const band = document.querySelector(
        "[data-testid='darkband']",
      ) as HTMLElement | null;
      band?.scrollIntoView({ block: "center" });
    });

    await expect
      .poll(async () => currentPhase(page), { timeout: 1500 })
      .toBe("before");
    await expect
      .poll(async () => currentPhase(page), { timeout: 1500 })
      .toBe("passing");
    await expect
      .poll(async () => currentPhase(page), { timeout: 2000 })
      .toBe("after");
    await expect
      .poll(async () => currentPhase(page), { timeout: 2000 })
      .toBe("hold");
  });

  test("Replay button restarts the cycle", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => {
      const band = document.querySelector(
        "[data-testid='darkband']",
      ) as HTMLElement | null;
      band?.scrollIntoView({ block: "center" });
    });
    await expect
      .poll(async () => currentPhase(page), { timeout: 2500 })
      .toBe("hold");

    await page.getByRole("button", { name: /^replay$/i }).click();
    await expect
      .poll(async () => currentPhase(page), { timeout: 500 })
      .toBe("before");
    await expect
      .poll(async () => currentPhase(page), { timeout: 2000 })
      .toBe("hold");
  });

  test("live line keeps stable geometry across every phase, even though token width differs from raw width", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => {
      const band = document.querySelector(
        "[data-testid='darkband']",
      ) as HTMLElement | null;
      band?.scrollIntoView({ block: "center" });
    });
    const samples = await page.evaluate<
      Array<{ phase: string; width: number; height: number }>
    >(async () => {
      const live = document.querySelector(
        "[data-testid='darkband-live']",
      ) as HTMLElement | null;
      if (!live) return [];
      const seen: Record<string, { width: number; height: number }> = {};
      for (let elapsed = 0; elapsed < 1400 && Object.keys(seen).length < 4; elapsed += 30) {
        const phase = live.dataset.phase ?? "";
        if (phase && !seen[phase]) {
          const rect = live.getBoundingClientRect();
          seen[phase] = { width: rect.width, height: rect.height };
        }
        await new Promise((r) => setTimeout(r, 30));
      }
      return Object.entries(seen).map(([phase, box]) => ({
        phase,
        width: box.width,
        height: box.height,
      }));
    });
    expect(samples.length).toBeGreaterThanOrEqual(3);
    const reference = samples[0];
    for (const box of samples.slice(1)) {
      expect(Math.abs(box.width - reference.width)).toBeLessThanOrEqual(0.5);
      expect(Math.abs(box.height - reference.height)).toBeLessThanOrEqual(0.5);
    }
  });

  test("with prefers-reduced-motion: line holds on after from the start and no Replay button renders", async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(200);
    expect(await currentPhase(page)).toBe("hold");
    await expect(
      page.getByRole("button", { name: /^replay$/i }),
    ).toHaveCount(0);
    await expect(
      page.locator("[data-testid='storyboard-frame-passing']"),
    ).toHaveCount(0);
  });

  test("passing strips change opacity as the phase changes", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(() => {
      const band = document.querySelector(
        "[data-testid='darkband']",
      ) as HTMLElement | null;
      band?.scrollIntoView({ block: "center" });
    });

    await expect
      .poll(async () => currentPhase(page), { timeout: 2000 })
      .toBe("passing");
    const passingOpacity = await page.evaluate(() => {
      const el = document.querySelector(
        "[data-testid='darkband-live'] [data-variant='passing']",
      ) as HTMLElement | null;
      return el ? Number.parseFloat(window.getComputedStyle(el).opacity) : 0;
    });
    expect(passingOpacity).toBeGreaterThan(0.5);

    await expect
      .poll(async () => currentPhase(page), { timeout: 2000 })
      .toBe("hold");
    const holdOpacity = await page.evaluate(() => {
      const el = document.querySelector(
        "[data-testid='darkband-live'] [data-variant='passing']",
      ) as HTMLElement | null;
      return el ? Number.parseFloat(window.getComputedStyle(el).opacity) : 1;
    });
    expect(holdOpacity).toBeLessThan(0.5);
  });
});
