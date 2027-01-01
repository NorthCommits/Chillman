import { describe, it, expect } from "vitest";
import { render, screen, within } from "@testing-library/react";
import IdentifierHighlight from "../IdentifierHighlight";
import type { PlaygroundDetection } from "../../api";

function det(
  identifier_type: PlaygroundDetection["identifier_type"],
  start: number,
  end: number,
  token: string,
): PlaygroundDetection {
  return { identifier_type, start, end, token };
}

describe("IdentifierHighlight", () => {
  it("is aria-hidden and renders nothing marked when detections are empty", () => {
    const { container } = render(
      <IdentifierHighlight
        text="hello world"
        detections={[]}
        scrollTop={0}
        scrollLeft={0}
        activeIndex={null}
        width={null}
      />,
    );
    expect(screen.getByTestId("identifier-overlay")).toHaveAttribute(
      "aria-hidden",
      "true",
    );
    expect(container.querySelectorAll("mark")).toHaveLength(0);
  });

  it("wraps each detection in a mark and slices its text by code points", () => {
    const text = "My PAN is ABCPE1234F";
    render(
      <IdentifierHighlight
        text={text}
        detections={[det("PAN", 10, 20, "<PAN_1>")]}
        scrollTop={0}
        scrollLeft={0}
        activeIndex={null}
        width={null}
      />,
    );
    const mark = screen.getByTestId("identifier-overlay").querySelector("mark")!;
    expect(mark.textContent).toBe("ABCPE1234F");
    expect(mark.getAttribute("data-offset-start")).toBe("10");
    expect(mark.getAttribute("data-offset-end")).toBe("20");
  });

  it("slices Devanagari text by code points (not UTF-16 units)", () => {
    const text = "मेरा फोन 9876543210 है";
    const phoneStart = Array.from(text).indexOf("9");
    const phoneEnd = phoneStart + 10;
    render(
      <IdentifierHighlight
        text={text}
        detections={[det("PHONE", phoneStart, phoneEnd, "<PHONE_1>")]}
        scrollTop={0}
        scrollLeft={0}
        activeIndex={null}
        width={null}
      />,
    );
    const mark = screen.getByTestId("identifier-overlay").querySelector("mark")!;
    expect(mark.textContent).toBe("9876543210");
  });

  it("handles a leading emoji cluster so the identifier after it is sliced correctly", () => {
    const emoji = "👨‍👩‍👧";
    const text = `${emoji} ABCPE1234F here`;
    const chars = Array.from(text);
    const start = chars.indexOf("A");
    const end = start + 10;
    render(
      <IdentifierHighlight
        text={text}
        detections={[det("PAN", start, end, "<PAN_1>")]}
        scrollTop={0}
        scrollLeft={0}
        activeIndex={null}
        width={null}
      />,
    );
    const mark = screen.getByTestId("identifier-overlay").querySelector("mark")!;
    expect(mark.textContent).toBe("ABCPE1234F");
  });

  it("paints multiple marks in the order the detections span the text", () => {
    const text = "My PAN is ABCPE1234F and my phone is 9876543210.";
    render(
      <IdentifierHighlight
        text={text}
        detections={[
          det("PAN", 10, 20, "<PAN_1>"),
          det("PHONE", 37, 47, "<PHONE_1>"),
        ]}
        scrollTop={0}
        scrollLeft={0}
        activeIndex={null}
        width={null}
      />,
    );
    const marks = within(screen.getByTestId("identifier-overlay")).getAllByText(
      (_, node) => node?.tagName === "MARK",
    );
    expect(marks).toHaveLength(2);
    expect(marks[0].textContent).toBe("ABCPE1234F");
    expect(marks[1].textContent).toBe("9876543210");
  });

  it("flags the active mark so the matching chip's hover state can light it up", () => {
    render(
      <IdentifierHighlight
        text="My PAN is ABCPE1234F"
        detections={[det("PAN", 10, 20, "<PAN_1>")]}
        scrollTop={0}
        scrollLeft={0}
        activeIndex={0}
        width={null}
      />,
    );
    const mark = screen.getByTestId("identifier-overlay").querySelector("mark")!;
    expect(mark.className).toMatch(/identifier-mark--active/);
  });
});
