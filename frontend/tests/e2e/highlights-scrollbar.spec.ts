import { test, expect } from "@playwright/test";

test.use({
  launchOptions: {
    ignoreDefaultArgs: ["--hide-scrollbars"],
  },
});

test("overlay content width matches the textarea's when a scrollbar is visible", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const prefix = "X".repeat(30);
  const lines = "ok\n".repeat(9).trimEnd();
  const text = `${prefix} ABCPE1234F\n${lines}`;
  const start = text.indexOf("ABCPE1234F");
  const end = start + 10;
  await page.route("**/v1/playground/run", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        masked_text: `${text.slice(0, start)}<PAN_1>${text.slice(end)}`,
        detections: [
          { identifier_type: "PAN", start, end, token: "<PAN_1>" },
        ],
        reply_masked: null,
        reply_restored: null,
        model_error: null,
      }),
    });
  });
  await page.goto("/");
  await page.addStyleTag({
    content:
      ".field-textarea::-webkit-scrollbar { width: 15px; background: transparent; }",
  });
  await page.evaluate(() => document.fonts.ready);
  await page.getByRole("textbox").fill(text);
  await page.getByRole("button", { name: /^run$/i }).click();
  await page.locator("[data-testid='identifier-overlay'] mark").first().waitFor();

  await page.evaluate(() => {
    const ta = document.querySelector(".field-textarea") as HTMLTextAreaElement;
    ta.scrollTop = 0;
    ta.dispatchEvent(new Event("scroll", { bubbles: true }));
  });

  const box = await page.evaluate(() => {
    const ta = document.querySelector(".field-textarea") as HTMLTextAreaElement;
    const overlay = document.querySelector(
      "[data-testid='identifier-overlay']",
    ) as HTMLElement;
    const mark = document.querySelector(
      "[data-testid='identifier-overlay'] mark",
    ) as HTMLElement;
    const taStyle = window.getComputedStyle(ta);
    return {
      taScrollHeight: ta.scrollHeight,
      taClientHeight: ta.clientHeight,
      taClientWidth: ta.clientWidth,
      overlayClientWidth: overlay.clientWidth,
      lineHeight: Number.parseFloat(taStyle.lineHeight),
      markOffset: mark.getBoundingClientRect().top -
        ta.getBoundingClientRect().top,
    };
  });

  expect(box.taScrollHeight).toBeGreaterThan(box.taClientHeight);
  expect(box.overlayClientWidth).toBe(box.taClientWidth);
  expect(box.markOffset).toBeGreaterThan(box.lineHeight * 0.5);
});
