import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import ScrollSequence from "../ScrollSequence";

describe("ScrollSequence", () => {
  it("renders all five step sections with stable ids step-01..step-05", () => {
    render(<ScrollSequence />);
    for (let n = 1; n <= 5; n++) {
      const section = screen.getByTestId(`step-section-${n}`);
      expect(section).toBeInTheDocument();
      expect(section).toHaveAttribute("id", `step-0${n}`);
    }
  });

  it("renders the StepTick nav rail", () => {
    render(<ScrollSequence />);
    expect(screen.getByTestId("steptick")).toBeInTheDocument();
  });

  it("every step copy is true to the backend: raw text received, token mapping private, only masked text reaches a model in the United States, missed identifiers sent as typed, reply restored", () => {
    render(<ScrollSequence />);
    const text = screen.getByTestId("scroll-sequence").textContent ?? "";
    expect(text).toMatch(/raw text/i);
    expect(text).toMatch(/token mapping/i);
    expect(text).toMatch(/United States/);
    expect(text).toMatch(/masked text/i);
    expect(text).toMatch(/sent as typed/i);
    expect(text).toMatch(/restore[ds]/i);
  });

  it("labels every example as made-up so it cannot read as the reader's own data", () => {
    render(<ScrollSequence />);
    for (let n = 1; n <= 5; n++) {
      const section = screen.getByTestId(`step-section-${n}`);
      expect(section.textContent ?? "").toMatch(/Made-up example/i);
    }
  });

  it("step 3 reuses the live line and does not repeat the three storyboard frames", () => {
    render(<ScrollSequence />);
    const step3 = screen.getByTestId("step-section-3");
    expect(step3.querySelector(".live-identifier")).not.toBeNull();
    expect(step3.querySelector("[data-testid^='storyboard-frame-']")).toBeNull();
  });

  it("step 3's copy matches the backend-approved wording (demo keeps mapping per-request, proxy stores it encrypted)", () => {
    render(<ScrollSequence />);
    const step3 = screen.getByTestId("step-section-3");
    const copy = step3.querySelector(".step-copy");
    expect(copy?.textContent).toBe(
      "The server swaps each detected identifier for a token. In this demo the mapping lasts only for your request. In the proxy itself, it is stored encrypted so replies can be restored and your records audited.",
    );
  });

  it("step 3's note reads only 'Made-up example.' with no storyboard aside", () => {
    render(<ScrollSequence />);
    const step3 = screen.getByTestId("step-section-3");
    const note = step3.querySelector(".step-note");
    expect(note?.textContent?.trim()).toBe("Made-up example.");
  });

  it("step 3 holds on the after state when prefers-reduced-motion is set", () => {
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
      render(<ScrollSequence />);
      const live = screen.getByTestId("step-3-live");
      expect(live).toHaveAttribute("data-phase", "hold");
      expect(live.className).toContain("darkband-live--after");
      for (let n = 1; n <= 5; n++) {
        expect(screen.getByTestId(`step-section-${n}`)).toBeInTheDocument();
      }
    } finally {
      window.matchMedia = original;
    }
  });
});
