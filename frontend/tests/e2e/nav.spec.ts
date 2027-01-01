import { test, expect } from "@playwright/test";

test.describe("NavBar responsive behavior", () => {
  test("at 1440 the GitHub link is visible", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await expect(page.getByRole("link", { name: /^github$/i })).toBeVisible();
  });

  test("at 390 the GitHub link collapses; Playground and Scoreboard stay", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await expect(
      page.getByRole("link", { name: /^github$/i }),
    ).not.toBeVisible();
    await expect(
      page.getByRole("link", { name: "Playground" }),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: "Scoreboard" }),
    ).toBeVisible();
  });

  test("there is no Menu panel trigger at 390", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await expect(page.getByRole("button", { name: /^menu$/i })).toHaveCount(0);
  });
});
