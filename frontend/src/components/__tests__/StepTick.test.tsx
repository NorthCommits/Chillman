import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import StepTick from "../StepTick";

describe("StepTick", () => {
  it("renders the five numbered labels from the spec", () => {
    render(<StepTick currentStep={1} />);
    for (const [n, label] of [
      [1, "Typed"],
      [2, "Detected"],
      [3, "Masked"],
      [4, "Sent"],
      [5, "Restored"],
    ] as const) {
      const link = screen.getByRole("link", {
        name: new RegExp(`0${n}\\s*${label}`, "i"),
      });
      expect(link).toBeInTheDocument();
      expect(link.getAttribute("href")).toBe(`#step-0${n}`);
    }
  });

  it("marks the current step as 'current', earlier steps as 'past', later as 'default'", () => {
    render(<StepTick currentStep={3} />);
    const tick = screen.getByTestId("steptick");
    expect(tick).toHaveAttribute("data-step-current", "3");
    expect(screen.getByTestId("steptick-item-1")).toHaveAttribute(
      "data-step-state",
      "past",
    );
    expect(screen.getByTestId("steptick-item-2")).toHaveAttribute(
      "data-step-state",
      "past",
    );
    expect(screen.getByTestId("steptick-item-3")).toHaveAttribute(
      "data-step-state",
      "current",
    );
    expect(screen.getByTestId("steptick-item-4")).toHaveAttribute(
      "data-step-state",
      "default",
    );
    expect(screen.getByTestId("steptick-item-5")).toHaveAttribute(
      "data-step-state",
      "default",
    );
  });

  it("exposes links as keyboard-reachable anchors (not buttons with click handlers)", () => {
    render(<StepTick currentStep={1} />);
    for (let n = 1; n <= 5; n++) {
      const link = screen.getByTestId(`steptick-item-${n}`).querySelector("a");
      expect(link).not.toBeNull();
      expect(link!.tagName).toBe("A");
      expect(link!.getAttribute("href")).toBe(`#step-0${n}`);
    }
  });
});
