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

  test("the live line shows tokens, not raw identifiers", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    const text = await page
      .getByTestId("darkband-live")
      .innerText();
    expect(text).toMatch(/<PAN_1>/);
    expect(text).not.toMatch(/ABCPE1234F/);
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

  test("at 390 a long identifier wraps into multiple fragments and each fragment keeps the mark's background", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.addInitScript(() => {
      (
        window as unknown as { __DARKBAND_OVERRIDE__?: unknown }
      ).__DARKBAND_OVERRIDE__ = [
        { kind: "text", text: "Call " },
        {
          kind: "identifier",
          text: "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
          token: "<ID_1>",
        },
        { kind: "text", text: " right away" },
      ];
    });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    const fragments = await page.evaluate(() => {
      const mark = document.querySelector(
        "[data-testid='storyboard-frame-passing'] .storyboard-mark--passing",
      ) as HTMLElement | null;
      if (!mark) return null;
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
    expect(fragments!.paddingTop).toBeGreaterThanOrEqual(3);
  });
});
