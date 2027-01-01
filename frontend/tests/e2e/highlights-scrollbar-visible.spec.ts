import { test, expect } from "@playwright/test";
import {
  assertAligned,
  editToLong,
  measure,
  runShort,
} from "./highlights-scrollbar";

test.use({
  launchOptions: { ignoreDefaultArgs: ["--hide-scrollbars"] },
});

test("visible scrollbars: overlay width matches before and after the scrollbar appears", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.addStyleTag({
    content:
      ".field-textarea::-webkit-scrollbar { width: 15px; background: transparent; }",
  });
  await page.evaluate(() => document.fonts.ready);

  await runShort(page);
  const before = await measure(page);
  expect(before!.taScrollHeight).toBe(before!.taClientHeight);
  await assertAligned(page);

  await editToLong(page);
  const after = await measure(page);
  expect(after!.taScrollHeight).toBeGreaterThan(after!.taClientHeight);
  await assertAligned(page);
});

test("visible scrollbars, macOS-style zero-width gutter: overlay width matches before and after", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.addStyleTag({
    content: ".field-textarea::-webkit-scrollbar { width: 0 }",
  });
  await page.evaluate(() => document.fonts.ready);

  await runShort(page);
  const before = await measure(page);
  expect(before!.taScrollHeight).toBe(before!.taClientHeight);
  await assertAligned(page);

  await editToLong(page);
  const after = await measure(page);
  expect(after!.taScrollHeight).toBeGreaterThan(after!.taClientHeight);
  await assertAligned(page);
});
