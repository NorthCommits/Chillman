import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import Footer from "../Footer";

describe("Footer", () => {
  it("is a footer landmark", () => {
    render(<Footer commitSha="abc1234" />);
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
  });

  it("renders the build SHA it is given", () => {
    render(<Footer commitSha="abc1234" />);
    expect(screen.getByText(/abc1234/)).toBeInTheDocument();
  });

  it("renders one OFL licence link per font family, three in total", () => {
    render(<Footer commitSha="abc1234" />);

    const fraunces = screen.getByRole("link", { name: /Fraunces.*OFL/ });
    const deva = screen.getByRole("link", { name: /Noto Serif Devanagari.*OFL/ });
    const mono = screen.getByRole("link", { name: /IBM Plex Mono.*OFL/ });

    expect(fraunces).toHaveAttribute("href", "/fonts/fraunces-LICENSE.txt");
    expect(deva).toHaveAttribute("href", "/fonts/noto-serif-devanagari-LICENSE.txt");
    expect(mono).toHaveAttribute("href", "/fonts/ibm-plex-mono-LICENSE.txt");

    const licenceLinks = screen
      .getAllByRole("link")
      .filter((node) => /OFL/.test(node.textContent ?? ""));
    expect(licenceLinks).toHaveLength(3);
  });

  it("renders the repository link with safe rel attributes", () => {
    render(<Footer commitSha="abc1234" />);
    const repo = screen.getByRole("link", { name: /github/i });
    expect(repo).toHaveAttribute("href", "https://github.com/NorthCommits/Chillman");
    expect(repo.getAttribute("rel") ?? "").toMatch(/noopener/);
    expect(repo.getAttribute("rel") ?? "").toMatch(/noreferrer/);
    expect(repo).toHaveAttribute("target", "_blank");
  });
});
