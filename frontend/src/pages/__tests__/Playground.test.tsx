import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Playground from "../Playground";
import type { PlaygroundResponse } from "../../api";

function okResponse(body: PlaygroundResponse): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

const MASKED_ONLY: PlaygroundResponse = {
  masked_text: "My PAN is <PAN_1>",
  detections: [
    { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
  ],
  reply_masked: null,
  reply_restored: null,
  model_error: null,
};

const MODEL_REPLY: PlaygroundResponse = {
  masked_text: "My PAN is <PAN_1>",
  detections: [
    { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
  ],
  reply_masked: "I noticed <PAN_1>.",
  reply_restored: "I noticed ABCPE1234F.",
  model_error: null,
};

const MODEL_TIMEOUT: PlaygroundResponse = {
  masked_text: "My PAN is <PAN_1>",
  detections: [
    { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
  ],
  reply_masked: null,
  reply_restored: null,
  model_error: "model_timeout",
};

describe("Playground", () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  const originalOnLine = Object.getOwnPropertyDescriptor(
    window.navigator,
    "onLine",
  );

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    if (originalOnLine) {
      Object.defineProperty(window.navigator, "onLine", originalOnLine);
    }
  });

  it("renders the section 4.1 hero copy: H1, lead line and inside-field notice", () => {
    render(<Playground />);
    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "A screen between your customers' data and the model",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Detected identifiers in English, Hindi and Hinglish become tokens before the model sees them. The reply comes back with the real values restored.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        /Made-up data only\. Our server receives the raw text.*Identifiers it misses are sent as typed\. Names and addresses are not masked\./,
      ),
    ).toBeInTheDocument();
  });

  it("ships with 'Ask the model' ticked", () => {
    render(<Playground />);
    expect(
      screen.getByRole("checkbox", { name: /ask the model/i }),
    ).toBeChecked();
  });

  it("submitting without the model sends use_model=false and renders the masked text, no model-off note", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(MASKED_ONLY));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("checkbox", { name: /ask the model/i }));
    await user.click(screen.getByRole("button", { name: /^run$/i }));

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const body = JSON.parse(fetchMock.mock.calls[0][1].body as string);
    expect(body).toEqual({ text: "My PAN is ABCPE1234F", use_model: false });

    expect(await screen.findByText("My PAN is <PAN_1>")).toBeInTheDocument();
    expect(
      screen.queryByText(/model is off in this environment/i),
    ).not.toBeInTheDocument();
  });

  it("submitting with the model shows the restored reply", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(MODEL_REPLY));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));

    const body = JSON.parse(fetchMock.mock.calls[0][1].body as string);
    expect(body).toEqual({ text: "My PAN is ABCPE1234F", use_model: true });

    expect(await screen.findByText("I noticed ABCPE1234F.")).toBeInTheDocument();
  });

  it("model error reply renders the banner named by the server", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(MODEL_TIMEOUT));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));

    expect(
      (await screen.findByRole("alert")).textContent,
    ).toMatch("The model took too long to reply.");
  });

  it("editing the text after a run clears the result", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(MODEL_REPLY));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));
    expect(await screen.findByText("I noticed ABCPE1234F.")).toBeInTheDocument();

    await user.type(screen.getByRole("textbox"), "!");
    expect(screen.queryByText("I noticed ABCPE1234F.")).not.toBeInTheDocument();
  });

  it("picking an example after a run clears the result", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(MODEL_REPLY));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));
    expect(await screen.findByText("I noticed ABCPE1234F.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /hindi phone/i }));
    expect(screen.queryByText("I noticed ABCPE1234F.")).not.toBeInTheDocument();
  });

  it("toggling 'Ask the model' after a run clears the result", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(MODEL_REPLY));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));
    expect(await screen.findByText("I noticed ABCPE1234F.")).toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: /ask the model/i }));
    expect(screen.queryByText("I noticed ABCPE1234F.")).not.toBeInTheDocument();
  });

  it("editing during the 429 cooldown does not clear the cooldown", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ reason: "rate_limited" }), {
        status: 429,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Too many runs in a short time. Wait a moment, then try again.",
    );

    await user.type(screen.getByRole("textbox"), "!");
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Too many runs in a short time. Wait a moment, then try again.",
    );
    expect(screen.getByRole("button", { name: /^run$/i })).toBeDisabled();
    expect(screen.getByTestId("field-cooldown")).toHaveTextContent(/\d+/);
  });

  it("token chip slices the text that was submitted, even when the textarea changes during loading", async () => {
    let resolveRun: (value: Response) => void = () => undefined;
    fetchMock.mockImplementationOnce(
      () => new Promise<Response>((resolve) => { resolveRun = resolve; }),
    );
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));
    await user.clear(screen.getByRole("textbox"));
    await user.type(screen.getByRole("textbox"), "something else");
    resolveRun(okResponse(MODEL_REPLY));

    const chipRaw = await screen.findByText(
      (_, node) =>
        node?.classList.contains("field-token-raw") === true &&
        node.textContent === "ABCPE1234F",
    );
    expect(chipRaw).toBeInTheDocument();
  });

  it("429 rate_limited opens the throttled state with a 30-second cooldown", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ reason: "rate_limited" }), {
        status: 429,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));

    expect(
      (await screen.findByRole("alert")).textContent,
    ).toMatch("Too many runs in a short time. Wait a moment, then try again.");
    expect(screen.getByRole("button", { name: /^run$/i })).toBeDisabled();
    expect(screen.getByTestId("field-cooldown")).toHaveTextContent("30");
  });

  it("429 daily_limit shows the day-used-up banner with no cooldown", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ reason: "daily_limit" }), {
        status: 429,
        headers: { "Content-Type": "application/json" },
      }),
    );
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));

    expect(
      (await screen.findByRole("alert")).textContent,
    ).toMatch("The demo's daily limit for this connection is used up. Come back tomorrow.");
    expect(screen.getByRole("button", { name: /^run$/i })).toBeDisabled();
    expect(screen.queryByTestId("field-cooldown")).toBeNull();
  });

  it("network error while online maps to request_failed", async () => {
    Object.defineProperty(window.navigator, "onLine", {
      configurable: true,
      get: () => true,
    });
    fetchMock.mockRejectedValueOnce(new Error("boom"));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));

    expect((await screen.findByRole("alert")).textContent).toMatch(
      "The request did not reach the server. Check the network and try again.",
    );
  });

  it("network error while offline maps to the offline banner", async () => {
    Object.defineProperty(window.navigator, "onLine", {
      configurable: true,
      get: () => false,
    });
    fetchMock.mockRejectedValueOnce(new Error("boom"));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /^run$/i }));

    expect((await screen.findByRole("alert")).textContent).toMatch(
      "You are offline. Check the connection and try again.",
    );
  });
});
