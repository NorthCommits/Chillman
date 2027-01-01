import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import NavBar from "../NavBar";

describe("NavBar", () => {
  it("is a navigation landmark", () => {
    render(<NavBar pathname="/" />);
    expect(screen.getByRole("navigation")).toBeInTheDocument();
  });

  it("renders the Chilman wordmark linked to home", () => {
    render(<NavBar pathname="/" />);
    const wordmark = screen.getByRole("link", { name: /^chilman$/i });
    expect(wordmark).toHaveAttribute("href", "/");
    expect(wordmark).not.toHaveAttribute("aria-current");
  });

  it("renders Playground and Scoreboard as inline text links", () => {
    render(<NavBar pathname="/" />);
    const playground = screen.getByRole("link", { name: "Playground" });
    const scoreboard = screen.getByRole("link", { name: "Scoreboard" });
    expect(playground).toHaveAttribute("href", "/");
    expect(scoreboard).toHaveAttribute("href", "/scoreboard");
  });

  it("renders GitHub as an external link, marked to hide below the 390 breakpoint", () => {
    render(<NavBar pathname="/" />);
    const github = screen.getByRole("link", { name: /^github$/i });
    expect(github).toHaveAttribute("href", "https://github.com/NorthCommits/Chillman");
    expect(github.getAttribute("rel") ?? "").toMatch(/noopener/);
    expect(github.getAttribute("rel") ?? "").toMatch(/noreferrer/);
    expect(github).toHaveAttribute("target", "_blank");
    expect(github.className).toMatch(/narrow-hidden|hide-on-narrow|hide-narrow/);
  });

  it("marks the Playground link as the current page on /", () => {
    render(<NavBar pathname="/" />);
    expect(screen.getByRole("link", { name: "Playground", current: "page" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Scoreboard" })).not.toHaveAttribute("aria-current");
  });

  it("marks the Scoreboard link as the current page on /scoreboard", () => {
    render(<NavBar pathname="/scoreboard" />);
    expect(screen.getByRole("link", { name: "Scoreboard", current: "page" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Playground" })).not.toHaveAttribute("aria-current");
  });

  it("does not render a primary action button", () => {
    render(<NavBar pathname="/" />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
