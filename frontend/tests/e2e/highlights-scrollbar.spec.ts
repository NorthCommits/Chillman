import { test, expect } from "@playwright/test";
import {
  assertAligned,
  editToLong,
  measure,
  runShort,
} from "./highlights-scrollbar";

test("default headless: overlay width matches before and after the scrollbar would appear", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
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
