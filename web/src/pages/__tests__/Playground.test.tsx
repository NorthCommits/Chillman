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

function throttledResponse(): Response {
  return new Response("Too Many Requests", { status: 429 });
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
  reply_masked: "I noticed <PAN_1> in your note.",
  reply_restored: "I noticed ABCPE1234F in your note.",
  model_error: null,
};

const MODEL_FAILED: PlaygroundResponse = {
  masked_text: "My PAN is <PAN_1>",
  detections: [
    { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
  ],
  reply_masked: null,
  reply_restored: null,
  model_error: "model_error",
};

describe("Playground", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("submitting without the model shows original and masked text, sends use_model false", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(MASKED_ONLY));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByRole("button", { name: /run/i }));

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const body = JSON.parse(fetchMock.mock.calls[0][1].body as string);
    expect(body).toEqual({ text: "My PAN is ABCPE1234F", use_model: false });

    expect(await screen.findByText("My PAN is <PAN_1>")).toBeInTheDocument();
    const input = screen.getByRole("heading", { name: /your input/i })
      .nextElementSibling as HTMLElement;
    expect(input.textContent).toBe("My PAN is ABCPE1234F");
    expect(screen.queryByText(/model reply \(masked\)/i)).not.toBeInTheDocument();
    expect(
      screen.queryByText(/model reply \(restored\)/i),
    ).not.toBeInTheDocument();
  });

  it("toggling 'Ask the model' sends use_model true and shows both reply fields", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(MODEL_REPLY));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByLabelText(/ask the model/i));
    await user.click(screen.getByRole("button", { name: /run/i }));

    const body = JSON.parse(fetchMock.mock.calls[0][1].body as string);
    expect(body.use_model).toBe(true);

    expect(
      await screen.findByText("I noticed <PAN_1> in your note."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("I noticed ABCPE1234F in your note."),
    ).toBeInTheDocument();
  });

  it("HTTP 429 shows throttle notice and keeps the typed text", async () => {
    fetchMock.mockResolvedValueOnce(throttledResponse());
    const user = userEvent.setup();
    render(<Playground />);

    const textarea = screen.getByLabelText(/your text/i) as HTMLTextAreaElement;
    await user.clear(textarea);
    await user.type(textarea, "hello world");
    await user.click(screen.getByRole("button", { name: /run/i }));

    expect(
      await screen.findByText(/too many requests, try again shortly/i),
    ).toBeInTheDocument();
    expect(textarea.value).toBe("hello world");
  });

  it("response with model_error still shows masked text and an inline error", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(MODEL_FAILED));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByLabelText(/ask the model/i));
    await user.click(screen.getByRole("button", { name: /run/i }));

    expect(await screen.findByText("My PAN is <PAN_1>")).toBeInTheDocument();
    expect(screen.getByText(/model call failed/i)).toBeInTheDocument();
    expect(screen.queryByText(/model reply \(masked\)/i)).not.toBeInTheDocument();
  });

  it("notice contains the three required claims", () => {
    render(<Playground />);
    const notice = screen.getByRole("note");
    expect(notice.textContent).toMatch(/made-up/i);
    expect(notice.textContent).toMatch(/united states|\bus\b/i);
    expect(notice.textContent).toMatch(/names and addresses are not masked/i);
  });

  it("renders replies as text, not HTML", async () => {
    const payload: PlaygroundResponse = {
      masked_text: "x",
      detections: [],
      reply_masked: "<script>alert(1)</script>",
      reply_restored: "<script>alert(1)</script>",
      model_error: null,
    };
    fetchMock.mockResolvedValueOnce(okResponse(payload));
    const user = userEvent.setup();
    render(<Playground />);

    await user.click(screen.getByLabelText(/ask the model/i));
    await user.click(screen.getByRole("button", { name: /run/i }));

    const matches = await screen.findAllByText("<script>alert(1)</script>");
    expect(matches.length).toBeGreaterThanOrEqual(1);
    expect(document.querySelector("script")).toBeNull();
  });
});
