import { test, expect } from "@playwright/test";

type Detection = {
  identifier_type: string;
  start: number;
  end: number;
  token: string;
};

function playgroundResponse(
  maskedText: string,
  detections: Detection[],
): string {
  return JSON.stringify({
    masked_text: maskedText,
    detections,
    reply_masked: null,
    reply_restored: null,
    model_error: null,
  });
}

async function stubRun(
  page: import("@playwright/test").Page,
  body: string,
): Promise<void> {
  await page.route("**/v1/playground/run", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body,
    });
  });
}

async function runWith(
  page: import("@playwright/test").Page,
  text: string,
): Promise<void> {
  const textarea = page.getByRole("textbox");
  await textarea.fill(text);
  await page.getByRole("button", { name: /^run$/i }).click();
  await page.locator("[data-testid='identifier-overlay'] mark").first().waitFor();
}

async function overlayAndMarkRects(
  page: import("@playwright/test").Page,
  index: number,
) {
  return await page.evaluate((i: number) => {
    const textarea = document.querySelector(
      ".field-textarea",
    ) as HTMLTextAreaElement | null;
    const overlay = document.querySelector(
      "[data-testid='identifier-overlay']",
    ) as HTMLElement | null;
    const marks = document.querySelectorAll(
      "[data-testid='identifier-overlay'] mark",
    );
    const mark = marks[i] as HTMLElement | undefined;
    if (!textarea || !overlay || !mark) return null;
    const taStyle = window.getComputedStyle(textarea);
    const overlayStyle = window.getComputedStyle(overlay);
    const toNum = (v: string) => Number.parseFloat(v);
    return {
      textarea: textarea.getBoundingClientRect().toJSON(),
      overlay: overlay.getBoundingClientRect().toJSON(),
      mark: mark.getBoundingClientRect().toJSON(),
      markCount: marks.length,
      lineHeight: toNum(taStyle.lineHeight),
      taFontSize: taStyle.fontSize,
      overlayFontSize: overlayStyle.fontSize,
      taFontFamily: taStyle.fontFamily,
      overlayFontFamily: overlayStyle.fontFamily,
      taPadding: taStyle.padding,
      overlayPadding: overlayStyle.padding,
    };
  }, index);
}

test.describe("IdentifierHighlight alignment", () => {
  test.beforeEach(async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
  });

  test("overlay shares the textarea's box, font and padding", async ({
    page,
  }) => {
    await stubRun(
      page,
      playgroundResponse("My PAN is <PAN_1>", [
        { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
      ]),
    );
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await runWith(page, "My PAN is ABCPE1234F");

    const rects = await overlayAndMarkRects(page, 0);
    expect(rects).not.toBeNull();
    expect(rects!.overlay.x).toBe(rects!.textarea.x);
    expect(rects!.overlay.y).toBe(rects!.textarea.y);
    expect(rects!.overlay.width).toBe(rects!.textarea.width);
    expect(rects!.overlay.height).toBe(rects!.textarea.height);
    expect(rects!.taFontFamily).toBe(rects!.overlayFontFamily);
    expect(rects!.taFontSize).toBe(rects!.overlayFontSize);
    expect(rects!.taPadding).toBe(rects!.overlayPadding);
  });

  test("English PAN mark sits on the first line within the textarea's content box", async ({
    page,
  }) => {
    await stubRun(
      page,
      playgroundResponse("My PAN is <PAN_1>", [
        { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
      ]),
    );
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await runWith(page, "My PAN is ABCPE1234F");

    const rects = await overlayAndMarkRects(page, 0);
    expect(rects!.mark.width).toBeGreaterThan(0);
    expect(rects!.mark.height).toBeGreaterThan(0);
    expect(rects!.mark.top).toBeGreaterThanOrEqual(rects!.textarea.top - 1);
    expect(rects!.mark.left).toBeGreaterThanOrEqual(rects!.textarea.left);
    expect(rects!.mark.right).toBeLessThanOrEqual(rects!.textarea.right + 1);
    expect(rects!.mark.top - rects!.textarea.top).toBeLessThan(
      rects!.lineHeight * 1.5,
    );
  });

  test("Hindi phone number mark is placed and sized against the Devanagari text", async ({
    page,
  }) => {
    const text = "मेरा फोन 9876543210 है";
    const chars = Array.from(text);
    const start = chars.indexOf("9");
    const end = start + 10;
    await stubRun(
      page,
      playgroundResponse(text, [
        { identifier_type: "PHONE", start, end, token: "<PHONE_1>" },
      ]),
    );
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await runWith(page, text);

    const rects = await overlayAndMarkRects(page, 0);
    expect(rects!.mark.width).toBeGreaterThan(40);
    expect(rects!.mark.top - rects!.textarea.top).toBeLessThan(
      rects!.lineHeight * 1.5,
    );
    expect(rects!.mark.right).toBeLessThanOrEqual(rects!.textarea.right + 1);
  });

  test("emoji before the identifier does not misalign the mark", async ({
    page,
  }) => {
    const emoji = "👨‍👩‍👧";
    const text = `${emoji} ABCPE1234F here`;
    const chars = Array.from(text);
    const start = chars.indexOf("A");
    const end = start + 10;
    await stubRun(
      page,
      playgroundResponse(text, [
        { identifier_type: "PAN", start, end, token: "<PAN_1>" },
      ]),
    );
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await runWith(page, text);

    const rects = await overlayAndMarkRects(page, 0);
    expect(rects!.mark.left).toBeGreaterThan(rects!.textarea.left);
    expect(rects!.mark.right).toBeLessThan(rects!.textarea.right);
    expect(rects!.mark.top - rects!.textarea.top).toBeLessThan(
      rects!.lineHeight * 1.5,
    );
  });

  test("wrapped line places the mark below the first line", async ({
    page,
  }) => {
    const filler = "x".repeat(200);
    const text = `${filler} ABCPE1234F tail`;
    const chars = Array.from(text);
    const start = chars.indexOf("A", filler.length);
    const end = start + 10;
    await stubRun(
      page,
      playgroundResponse(text, [
        { identifier_type: "PAN", start, end, token: "<PAN_1>" },
      ]),
    );
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await runWith(page, text);

    const rects = await overlayAndMarkRects(page, 0);
    expect(rects!.mark.top - rects!.textarea.top).toBeGreaterThan(
      rects!.lineHeight,
    );
  });

  test("scrolling the textarea moves the mark with its text", async ({
    page,
  }) => {
    const lines = Array.from({ length: 40 }, (_, i) => `line ${i}`).join("\n");
    const tail = "\ntail ABCPE1234F end";
    const text = lines + tail;
    const chars = Array.from(text);
    const start = chars.lastIndexOf("A");
    const end = start + 10;
    await stubRun(
      page,
      playgroundResponse(text, [
        { identifier_type: "PAN", start, end, token: "<PAN_1>" },
      ]),
    );
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await runWith(page, text);

    await page.evaluate(() => {
      const ta = document.querySelector(".field-textarea") as HTMLTextAreaElement;
      ta.scrollTop = 0;
      ta.dispatchEvent(new Event("scroll", { bubbles: true }));
    });
    const before = await overlayAndMarkRects(page, 0);
    const beforeOverlayScroll = await page.evaluate(
      () =>
        (
          document.querySelector(
            "[data-testid='identifier-overlay']",
          ) as HTMLElement
        ).scrollTop,
    );
    await page.evaluate(() => {
      const ta = document.querySelector(".field-textarea") as HTMLTextAreaElement;
      ta.scrollTop = ta.scrollHeight;
      ta.dispatchEvent(new Event("scroll", { bubbles: true }));
    });
    const after = await overlayAndMarkRects(page, 0);
    const afterOverlayScroll = await page.evaluate(
      () =>
        (
          document.querySelector(
            "[data-testid='identifier-overlay']",
          ) as HTMLElement
        ).scrollTop,
    );
    expect(afterOverlayScroll).toBeGreaterThan(beforeOverlayScroll);
    expect(after!.mark.top).toBeLessThan(before!.mark.top - 50);
  });

  test("at 390 wide the mark still sits inside the textarea", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await stubRun(
      page,
      playgroundResponse("My PAN is <PAN_1>", [
        { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
      ]),
    );
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await runWith(page, "My PAN is ABCPE1234F");

    const rects = await overlayAndMarkRects(page, 0);
    expect(rects!.mark.width).toBeGreaterThan(0);
    expect(rects!.mark.left).toBeGreaterThanOrEqual(rects!.textarea.left);
    expect(rects!.mark.right).toBeLessThanOrEqual(rects!.textarea.right + 1);
  });

  test("editing the text after a run removes the overlay", async ({ page }) => {
    await stubRun(
      page,
      playgroundResponse("My PAN is <PAN_1>", [
        { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
      ]),
    );
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await runWith(page, "My PAN is ABCPE1234F");

    await page.getByRole("textbox").press("End");
    await page.keyboard.type("!");

    await expect(page.locator("[data-testid='identifier-overlay']")).toHaveCount(
      0,
    );
  });
});
