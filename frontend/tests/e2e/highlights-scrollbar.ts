import { expect, type Page } from "@playwright/test";

const PREFIX = "X".repeat(30);
const IDENTIFIER = "ABCPE1234F";
export const SHORT_TEXT = `${PREFIX} ${IDENTIFIER}`;
export const LONG_TEXT = `${SHORT_TEXT}\n${"ok\n".repeat(9).trimEnd()}`;
export const START = SHORT_TEXT.indexOf(IDENTIFIER);
export const END = START + IDENTIFIER.length;

export type Measurement = {
  taScrollHeight: number;
  taClientHeight: number;
  taClientWidth: number;
  overlayClientWidth: number;
  lineHeight: number;
  markTop: number;
  markHeight: number;
  markLeft: number;
  markRight: number;
  taLeft: number;
  taRight: number;
};

async function stubRun(page: Page, body: string): Promise<void> {
  await page.route("**/v1/playground/run", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body,
    });
  });
}

function responseBody(text: string): string {
  return JSON.stringify({
    masked_text: `${text.slice(0, START)}<PAN_1>${text.slice(END)}`,
    detections: [
      { identifier_type: "PAN", start: START, end: END, token: "<PAN_1>" },
    ],
    reply_masked: null,
    reply_restored: null,
    model_error: null,
  });
}

export async function measure(page: Page): Promise<Measurement | null> {
  return await page.evaluate(() => {
    const ta = document.querySelector(
      ".field-textarea",
    ) as HTMLTextAreaElement | null;
    const overlay = document.querySelector(
      "[data-testid='identifier-overlay']",
    ) as HTMLElement | null;
    const mark = document.querySelector(
      "[data-testid='identifier-overlay'] mark",
    ) as HTMLElement | null;
    if (!ta || !overlay || !mark) return null;
    const taStyle = window.getComputedStyle(ta);
    const taRect = ta.getBoundingClientRect();
    const markRect = mark.getBoundingClientRect();
    return {
      taScrollHeight: ta.scrollHeight,
      taClientHeight: ta.clientHeight,
      taClientWidth: ta.clientWidth,
      overlayClientWidth: overlay.clientWidth,
      lineHeight: Number.parseFloat(taStyle.lineHeight),
      markTop: markRect.top - taRect.top,
      markHeight: markRect.height,
      markLeft: markRect.left,
      markRight: markRect.right,
      taLeft: taRect.left,
      taRight: taRect.right,
    };
  });
}

async function selectionLineTop(page: Page): Promise<number> {
  return await page.evaluate(
    ({ start, end }) => {
      const ta = document.querySelector(
        ".field-textarea",
      ) as HTMLTextAreaElement;
      const mirror = document.createElement("div");
      const style = window.getComputedStyle(ta);
      for (const prop of [
        "fontFamily",
        "fontSize",
        "fontWeight",
        "letterSpacing",
        "lineHeight",
        "padding",
        "border",
        "boxSizing",
        "whiteSpace",
        "overflowWrap",
        "wordBreak",
        "tabSize",
      ] as const) {
        mirror.style[prop as keyof CSSStyleDeclaration] = style[
          prop as keyof CSSStyleDeclaration
        ] as string;
      }
      mirror.style.position = "absolute";
      mirror.style.visibility = "hidden";
      mirror.style.width = `${ta.clientWidth}px`;
      mirror.style.top = "0";
      mirror.style.left = "0";
      const text = ta.value;
      const before = document.createTextNode(text.slice(0, start));
      const marker = document.createElement("span");
      marker.textContent = text.slice(start, end);
      const after = document.createTextNode(text.slice(end));
      mirror.appendChild(before);
      mirror.appendChild(marker);
      mirror.appendChild(after);
      document.body.appendChild(mirror);
      const top = marker.getBoundingClientRect().top;
      const mirrorTop = mirror.getBoundingClientRect().top;
      mirror.remove();
      return top - mirrorTop;
    },
    { start: START, end: END },
  );
}

async function resetScroll(page: Page): Promise<void> {
  await page.evaluate(() => {
    const ta = document.querySelector(
      ".field-textarea",
    ) as HTMLTextAreaElement;
    ta.scrollTop = 0;
    ta.dispatchEvent(new Event("scroll", { bubbles: true }));
  });
}

export async function runShort(page: Page): Promise<void> {
  await stubRun(page, responseBody(SHORT_TEXT));
  await page.getByRole("textbox").fill(SHORT_TEXT);
  await page.getByRole("button", { name: /^run$/i }).click();
  await page.locator("[data-testid='identifier-overlay'] mark").first().waitFor();
  await resetScroll(page);
}

export async function editToLong(page: Page): Promise<void> {
  await page.unroute("**/v1/playground/run");
  await stubRun(page, responseBody(LONG_TEXT));
  await page.getByRole("textbox").fill(LONG_TEXT);
  await page.getByRole("button", { name: /^run$/i }).click();
  await page.locator("[data-testid='identifier-overlay'] mark").first().waitFor();
  await resetScroll(page);
}

export async function assertAligned(page: Page): Promise<void> {
  const measured = await measure(page);
  expect(measured).not.toBeNull();
  const expectedTop = await selectionLineTop(page);
  expect(measured!.overlayClientWidth).toBe(measured!.taClientWidth);
  expect(Math.abs(measured!.markTop - expectedTop)).toBeLessThanOrEqual(1);
  expect(measured!.markLeft).toBeGreaterThanOrEqual(measured!.taLeft - 2);
  expect(measured!.markRight).toBeLessThanOrEqual(measured!.taRight + 2);
}
