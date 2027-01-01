import { test, expect } from "@playwright/test";

test.describe("DarkBand layout and passing strips", () => {
  test("at 1440 the three frames sit side by side", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    const tops = await page.evaluate(() => {
      const frames = document.querySelectorAll(
        "[data-testid^='storyboard-frame-']",
      );
      return Array.from(frames).map(
        (frame) => frame.getBoundingClientRect().top,
      );
    });
    expect(tops).toHaveLength(3);
    expect(Math.abs(tops[0] - tops[1])).toBeLessThan(2);
    expect(Math.abs(tops[1] - tops[2])).toBeLessThan(2);
  });

  test("at 390 the frames stack vertically", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    const tops = await page.evaluate(() => {
      const frames = document.querySelectorAll(
        "[data-testid^='storyboard-frame-']",
      );
      return Array.from(frames).map(
        (frame) => frame.getBoundingClientRect().top,
      );
    });
    expect(tops).toHaveLength(3);
    expect(tops[1]).toBeGreaterThan(tops[0] + 20);
    expect(tops[2]).toBeGreaterThan(tops[1] + 20);
  });

  test("at rest the live line shows tokens to the reader, even though raw variants stay in the DOM for stable geometry", async ({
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
    await page.waitForFunction(
      () =>
        document
          .querySelector("[data-testid='darkband-live']")
          ?.getAttribute("data-phase") === "hold",
      null,
      { timeout: 3000 },
    );
    const visibleText = await page.evaluate(() => {
      const live = document.querySelector(
        "[data-testid='darkband-live']",
      ) as HTMLElement | null;
      if (!live) return "";
      const visible: string[] = [];
      for (const el of Array.from(live.children)) {
        if (!(el instanceof HTMLElement)) continue;
        if (!el.classList.contains("live-identifier")) {
          visible.push(el.textContent ?? "");
          continue;
        }
        const after = el.querySelector(
          "[data-variant='after']",
        ) as HTMLElement | null;
        visible.push(after?.textContent ?? "");
      }
      return visible.join("");
    });
    expect(visibleText).toMatch(/<PAN_1>/);
    expect(visibleText).not.toMatch(/ABCPE1234F/);
  });

  test("the example caption reads 'Example'", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await expect(
      page.getByRole("heading", { level: 2, name: "Example" }),
    ).toBeVisible();
  });

  test("passing marks carry box-decoration-break: clone so strips stay inside each wrap fragment", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    const styles = await page.evaluate(() => {
      const marks = document.querySelectorAll(
        "[data-testid='storyboard-frame-passing'] .storyboard-mark--passing",
      );
      return Array.from(marks).map((mark) => {
        const style = window.getComputedStyle(mark);
        return {
          webkit: style.getPropertyValue("-webkit-box-decoration-break"),
          std: style.getPropertyValue("box-decoration-break"),
        };
      });
    });
    expect(styles.length).toBeGreaterThan(0);
    for (const s of styles) {
      expect([s.webkit, s.std].some((v) => v === "clone")).toBe(true);
    }
  });

  test("at 390 a long identifier wraps into multiple fragments and each fragment keeps the mark's padding", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    const fragments = await page.evaluate(() => {
      const mark = document.querySelector(
        "[data-testid='storyboard-frame-passing'] .storyboard-mark--passing",
      ) as HTMLElement | null;
      if (!mark) return null;
      mark.textContent = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789ABCDEFGHIJKLMN";
      const rects = Array.from(mark.getClientRects()).map((rect) => ({
        width: rect.width,
        height: rect.height,
        left: rect.left,
      }));
      const paddingTop = Number.parseFloat(
        window.getComputedStyle(mark).paddingTop,
      );
      return { rects, paddingTop };
    });
    expect(fragments).not.toBeNull();
    expect(fragments!.rects.length).toBeGreaterThan(1);
    expect(fragments!.paddingTop).toBeGreaterThan(0);
  });
});
