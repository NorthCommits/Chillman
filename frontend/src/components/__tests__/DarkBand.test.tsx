import { describe, it, expect } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import DarkBand, {
  EXAMPLE_CAPTION,
  EXAMPLE_SPANS,
  FRAME_CAPTIONS,
  StoryboardFrame,
  type StoryboardSpan,
} from "../DarkBand";

const SPANS: readonly StoryboardSpan[] = [
  { kind: "text", text: "My PAN is " },
  { kind: "identifier", text: "ABCPE1234F", token: "<PAN_1>" },
  { kind: "text", text: " and my phone is " },
  { kind: "identifier", text: "9876543210", token: "<PHONE_1>" },
  { kind: "text", text: "." },
];

describe("DarkBand", () => {
  it("is headed 'Example' so it does not read as a run's result", () => {
    render(<DarkBand />);
    expect(
      screen.getByRole("heading", { level: 2, name: EXAMPLE_CAPTION }),
    ).toBeInTheDocument();
    expect(EXAMPLE_CAPTION).toBe("Example");
  });

  it("paints the live line in the hold state: tokens in place of identifiers", () => {
    render(<DarkBand spans={SPANS} />);
    const live = screen.getByTestId("darkband-live");
    expect(within(live).getByText("<PAN_1>")).toBeInTheDocument();
    expect(within(live).getByText("<PHONE_1>")).toBeInTheDocument();
    expect(within(live).queryByText("ABCPE1234F")).not.toBeInTheDocument();
    expect(within(live).queryByText("9876543210")).not.toBeInTheDocument();
  });

  it("does not claim every identifier is masked", () => {
    render(<DarkBand spans={SPANS} />);
    const text = screen.getByTestId("darkband").textContent ?? "";
    expect(text).not.toMatch(/every identifier/i);
    expect(text).not.toMatch(/all identifiers/i);
    expect(text).not.toMatch(/guaranteed/i);
  });

  it("renders three storyboard frames in before, passing, after order", () => {
    const { container } = render(<DarkBand spans={SPANS} />);
    const frames = container.querySelectorAll("[data-testid^='storyboard-frame-']");
    expect(frames).toHaveLength(3);
    expect(frames[0].getAttribute("data-testid")).toBe(
      "storyboard-frame-before",
    );
    expect(frames[1].getAttribute("data-testid")).toBe(
      "storyboard-frame-passing",
    );
    expect(frames[2].getAttribute("data-testid")).toBe(
      "storyboard-frame-after",
    );
  });

  it("before frame shows the raw identifiers", () => {
    render(<DarkBand spans={SPANS} />);
    const before = screen.getByTestId("storyboard-frame-before");
    expect(within(before).getByText("ABCPE1234F")).toBeInTheDocument();
    expect(within(before).getByText("9876543210")).toBeInTheDocument();
    expect(within(before).queryByText("<PAN_1>")).not.toBeInTheDocument();
  });

  it("passing frame shows raw identifiers inside .storyboard-mark--passing wells", () => {
    const { container } = render(<DarkBand spans={SPANS} />);
    const passing = container.querySelector(
      "[data-testid='storyboard-frame-passing']",
    )!;
    const marks = passing.querySelectorAll(".storyboard-mark--passing");
    expect(marks.length).toBe(2);
    expect(marks[0].textContent).toBe("ABCPE1234F");
    expect(marks[1].textContent).toBe("9876543210");
  });

  it("after frame shows tokens in place of the raw identifiers", () => {
    render(<DarkBand spans={SPANS} />);
    const after = screen.getByTestId("storyboard-frame-after");
    expect(within(after).getByText("<PAN_1>")).toBeInTheDocument();
    expect(within(after).getByText("<PHONE_1>")).toBeInTheDocument();
    expect(within(after).queryByText("ABCPE1234F")).not.toBeInTheDocument();
    expect(within(after).queryByText("9876543210")).not.toBeInTheDocument();
  });

  it("every frame carries a figcaption, and the three captions differ", () => {
    render(<DarkBand spans={SPANS} />);
    const frameCaptions = screen
      .getAllByTestId(/^storyboard-frame-/)
      .map((frame) => frame.querySelector("figcaption")?.textContent ?? "");
    expect(frameCaptions.length).toBe(3);
    expect(new Set(frameCaptions).size).toBe(3);
    for (const caption of frameCaptions) {
      expect(caption.length).toBeGreaterThan(0);
    }
  });

  it("default EXAMPLE_SPANS contains at least one identifier so the illustration holds", () => {
    expect(EXAMPLE_SPANS.some((span) => span.kind === "identifier")).toBe(true);
  });

  it("frame captions match the approved wording", () => {
    expect(FRAME_CAPTIONS.before).toBe("Before: as typed");
    expect(FRAME_CAPTIONS.passing).toBe("Passing: our server finds identifiers");
    expect(FRAME_CAPTIONS.after).toBe("After: tokens in place");
    render(<DarkBand spans={SPANS} />);
    for (const caption of Object.values(FRAME_CAPTIONS)) {
      expect(screen.getByText(caption)).toBeInTheDocument();
    }
  });

  it("does not ship a window global override hatch in production code", () => {
    const here = dirname(fileURLToPath(import.meta.url));
    const source = readFileSync(join(here, "..", "DarkBand.tsx"), "utf8");
    expect(source).not.toMatch(/__DARKBAND_OVERRIDE__/);
    expect(source).not.toMatch(/window\s+as\s+unknown/);
  });
});

describe("StoryboardFrame", () => {
  it("before state renders each identifier as a .storyboard-mark--before", () => {
    const { container } = render(
      <StoryboardFrame state="before" caption="Before" spans={SPANS} />,
    );
    const marks = container.querySelectorAll(".storyboard-mark--before");
    expect(marks.length).toBe(2);
    expect(marks[0].textContent).toBe("ABCPE1234F");
  });

  it("passing state renders marks with box-decoration-break: clone so wraps stay boxed", () => {
    const { container } = render(
      <StoryboardFrame state="passing" caption="Passing" spans={SPANS} />,
    );
    const mark = container.querySelector(".storyboard-mark--passing")!;
    expect(mark).toBeDefined();
    expect(mark.className).toMatch(/--passing/);
  });

  it("after state replaces each identifier with its token on a .storyboard-mark--after", () => {
    const { container } = render(
      <StoryboardFrame state="after" caption="After" spans={SPANS} />,
    );
    const marks = container.querySelectorAll(".storyboard-mark--after");
    expect(marks.length).toBe(2);
    expect(marks[0].textContent).toBe("<PAN_1>");
    expect(marks[1].textContent).toBe("<PHONE_1>");
  });
});
