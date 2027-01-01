import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import PageHeader from "../PageHeader";

describe("PageHeader", () => {
  it("renders its title as an H1", () => {
    render(<PageHeader title="A screen between your customers' data and the model" />);
    const heading = screen.getByRole("heading", { level: 1 });
    expect(heading).toHaveTextContent(
      "A screen between your customers' data and the model",
    );
  });

  it("wraps the H1 in a banner landmark so it reads as the page header", () => {
    render(<PageHeader title="Scoreboard" />);
    const banner = screen.getByRole("banner");
    expect(banner).toContainElement(screen.getByRole("heading", { level: 1 }));
  });

  it("does not inject an eyebrow or tracked-caps label", () => {
    const { container } = render(<PageHeader title="Scoreboard" />);
    const caps = Array.from(container.querySelectorAll("*")).filter((node) => {
      const text = node.textContent ?? "";
      return text.length > 0 && text === text.toUpperCase() && /[A-Z]/.test(text) && node.tagName !== "H1";
    });
    expect(caps).toEqual([]);
  });
});
