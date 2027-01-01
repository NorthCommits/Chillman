import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, within, waitFor } from "@testing-library/react";
// @ts-expect-error node builtin; web tsconfig omits @types/node
import fs from "node:fs";
// @ts-expect-error node builtin; web tsconfig omits @types/node
import path from "node:path";
import Scoreboard from "../Scoreboard";
import fixture from "../../results.example.json";
import type { BenchmarkResults } from "../../results";

declare const __dirname: string;

const RESULTS: BenchmarkResults = fixture as BenchmarkResults;

function okResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

function notFoundResponse(): Response {
  return new Response("Not Found", { status: 404 });
}

describe("Scoreboard", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders a section for every detector in the fixture", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(RESULTS));
    render(<Scoreboard />);

    for (const detector of RESULTS.detectors) {
      const heading = await screen.findByRole("heading", {
        level: 3,
        name: new RegExp(detector.name),
      });
      expect(heading).toBeInTheDocument();
    }
  });

  it("not_run detector shows its reason and no metric numbers", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(RESULTS));
    render(<Scoreboard />);

    const comprehend = RESULTS.detectors.find((d) => d.name === "comprehend")!;
    expect(comprehend.status).toBe("not_run");
    expect(comprehend.reason).toBe("AccessDeniedException");

    const section = await screen.findByLabelText("comprehend");
    expect(within(section).getByText("AccessDeniedException")).toBeInTheDocument();
    expect(within(section).queryByText(/Recall:/)).toBeNull();
    expect(within(section).queryByText(/Precision:/)).toBeNull();
    expect(within(section).queryByText(/Latency/)).toBeNull();
    expect(within(section).queryByText(/-/)).toBeNull();
  });

  it("per-type row with supported false renders 'unsupported', not a dash", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(RESULTS));
    render(<Scoreboard />);

    const section = await screen.findByLabelText("presidio");
    const upiRow = within(section)
      .getAllByRole("listitem")
      .find((li) => /^UPI\b/.test(li.textContent ?? ""))!;
    expect(upiRow.textContent?.toLowerCase()).toContain("unsupported");
    expect(upiRow.textContent).not.toMatch(/: -$/);
  });

  it("null metric fields render as '-'", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(RESULTS));
    render(<Scoreboard />);

    const section = await screen.findByLabelText("presidio");
    const items = within(section).getAllByRole("listitem");
    const find = (label: string) =>
      items.find((li) => li.textContent?.startsWith(label))!;

    expect(find("Recall (any type):").textContent).toBe("Recall (any type): -");
    expect(find("Precision:").textContent).toBe("Precision: -");
    expect(find("Latency p95:").textContent).toBe("Latency p95: -");
    expect(find("Cost per 1000:").textContent).toBe("Cost per 1000: -");
  });

  it("shows recall over supported types beside overall recall", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(RESULTS));
    render(<Scoreboard />);

    const section = await screen.findByLabelText("chilman_rules");
    const items = within(section).getAllByRole("listitem");
    const find = (label: string) =>
      items.find((li) => li.textContent?.startsWith(label))!;
    expect(find("Recall (supported types):").textContent).toBe(
      "Recall (supported types): 91.00%",
    );
  });

  it("labels latency as not comparable between local and API detectors", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(RESULTS));
    render(<Scoreboard />);

    const section = await screen.findByLabelText("chilman_rules");
    expect(
      within(section).getByText(/not comparable between local and API detectors/i),
    ).toBeInTheDocument();
  });

  it("shows 'Results not published yet' when fetch returns 404", async () => {
    fetchMock.mockResolvedValueOnce(notFoundResponse());
    render(<Scoreboard />);

    await waitFor(() => {
      expect(screen.getByText("Results not published yet")).toBeInTheDocument();
    });
  });

  it("shows 'Results not published yet' when fetch rejects", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("network down"));
    render(<Scoreboard />);

    await waitFor(() => {
      expect(screen.getByText("Results not published yet")).toBeInTheDocument();
    });
  });

  it("shows 'Results could not be read' when JSON does not validate", async () => {
    fetchMock.mockResolvedValueOnce(okResponse({ bogus: true }));
    render(<Scoreboard />);

    await waitFor(() => {
      expect(screen.getByText("Results could not be read")).toBeInTheDocument();
    });
  });

  it("shows 'Results not published yet' when the response has Content-Type text/html", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response("<!doctype html><html><body>index</body></html>", {
        status: 200,
        headers: { "Content-Type": "text/html; charset=utf-8" },
      }),
    );
    render(<Scoreboard />);

    await waitFor(() => {
      expect(screen.getByText("Results not published yet")).toBeInTheDocument();
    });
  });

  it("shows 'Results not published yet' when the body starts with an HTML tag and content-type is missing", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response("<!doctype html><html><body>SPA fallback</body></html>", {
        status: 200,
      }),
    );
    render(<Scoreboard />);

    await waitFor(() => {
      expect(screen.getByText("Results not published yet")).toBeInTheDocument();
    });
  });

  it("shows 'Results could not be read' when the body is neither HTML nor valid JSON", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response("not json at all", {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    render(<Scoreboard />);

    await waitFor(() => {
      expect(screen.getByText("Results could not be read")).toBeInTheDocument();
    });
  });
});

describe("example fixture is not shipped as /results.json", () => {
  it("frontend/public/results.json, if present, is not the example fixture", () => {
    const publicPath = path.join(__dirname, "../../../public/results.json");
    if (!fs.existsSync(publicPath)) return;
    const publicBytes = fs.readFileSync(publicPath);
    const fixturePath = path.join(__dirname, "../../results.example.json");
    const fixtureBytes = fs.readFileSync(fixturePath);
    expect(publicBytes.equals(fixtureBytes)).toBe(false);
  });
});
