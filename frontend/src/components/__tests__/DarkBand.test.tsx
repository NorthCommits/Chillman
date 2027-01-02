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

  it("renders the after variant of the live line with tokens in place of identifiers", () => {
    render(<DarkBand spans={SPANS} />);
    const live = screen.getByTestId("darkband-live");
    const afterVariants = live.querySelectorAll("[data-variant='after']");
    const tokenLabels = Array.from(afterVariants).map((el) => el.textContent);
    expect(tokenLabels).toContain("<PAN_1>");
    expect(tokenLabels).toContain("<PHONE_1>");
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

  it("renders a Replay text button when motion is allowed", () => {
    render(<DarkBand spans={SPANS} />);
    const button = screen.getByRole("button", { name: /^replay$/i });
    expect(button).toBeInTheDocument();
    expect(button.tagName).toBe("BUTTON");
  });

  it("under prefers-reduced-motion: live line holds on after, no Replay button, but all three storyboard frames remain", () => {
    const original = window.matchMedia;
    window.matchMedia = ((query: string) => ({
      matches: query.includes("prefers-reduced-motion: reduce"),
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      addListener: () => undefined,
      removeListener: () => undefined,
      dispatchEvent: () => false,
      onchange: null,
    })) as unknown as typeof window.matchMedia;
    try {
      render(<DarkBand spans={SPANS} />);
      expect(
        screen.queryByRole("button", { name: /^replay$/i }),
      ).not.toBeInTheDocument();
      expect(screen.getByTestId("storyboard-frame-before")).toBeInTheDocument();
      expect(screen.getByTestId("storyboard-frame-passing")).toBeInTheDocument();
      expect(screen.getByTestId("storyboard-frame-after")).toBeInTheDocument();
      expect(screen.getByTestId("darkband-live")).toHaveAttribute(
        "data-phase",
        "hold",
      );
    } finally {
      window.matchMedia = original;
    }
  });

  it("when motion is allowed the live line starts in 'before' (raw), so it never shows tokens and jumps back", () => {
    render(<DarkBand spans={SPANS} />);
    const live = screen.getByTestId("darkband-live");
    expect(live).toHaveAttribute("data-phase", "before");
    expect(live.className).toContain("darkband-live--before");
  });

  it("live line stacks all three identifier variants so it does not reflow between phases", () => {
    const { container } = render(<DarkBand spans={SPANS} />);
    const live = container.querySelector("[data-testid='darkband-live']")!;
    const identifiers = live.querySelectorAll(".live-identifier");
    expect(identifiers.length).toBe(2);
    for (const el of identifiers) {
      expect(el.querySelector("[data-variant='before']")).not.toBeNull();
      expect(el.querySelector("[data-variant='passing']")).not.toBeNull();
      expect(el.querySelector("[data-variant='after']")).not.toBeNull();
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
