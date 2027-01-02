import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Field, {
  INSIDE_FIELD_NOTICE,
  MAX_TEXT_LENGTH,
} from "../Field";
import type { FieldProps } from "../Field";
import type { PlaygroundResponse } from "../../api";

const EXAMPLES = [
  { label: "English PAN", text: "My PAN is ABCPE1234F" },
  { label: "Hindi phone", text: "मेरा फोन 9876543210 है" },
] as const;

const SUCCESS_RESPONSE: PlaygroundResponse = {
  masked_text: "My PAN is <PAN_1>",
  detections: [
    { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
  ],
  reply_masked: "I noticed <PAN_1>.",
  reply_restored: "I noticed ABCPE1234F.",
  model_error: null,
};

const NO_HITS_RESPONSE: PlaygroundResponse = {
  masked_text: "Hello world",
  detections: [],
  reply_masked: "Hi.",
  reply_restored: "Hi.",
  model_error: null,
};

const MODEL_OFF_RESPONSE: PlaygroundResponse = {
  masked_text: "My PAN is <PAN_1>",
  detections: [
    { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
  ],
  reply_masked: null,
  reply_restored: null,
  model_error: null,
};

const MODEL_ERROR_RESPONSE: PlaygroundResponse = {
  masked_text: "My PAN is <PAN_1>",
  detections: [
    { identifier_type: "PAN", start: 10, end: 20, token: "<PAN_1>" },
  ],
  reply_masked: null,
  reply_restored: null,
  model_error: "model_error",
};

function baseProps(overrides: Partial<FieldProps> = {}): FieldProps {
  return {
    value: "",
    onChange: vi.fn(),
    examples: EXAMPLES,
    onUseExample: vi.fn(),
    useModel: false,
    onToggleModel: vi.fn(),
    onRun: vi.fn(),
    state: { kind: "idle" },
    ...overrides,
  };
}

describe("Field", () => {
  it("shows the inside-field notice exactly as written in section 4.1", () => {
    render(<Field {...baseProps()} />);
    expect(screen.getByText(INSIDE_FIELD_NOTICE)).toBeInTheDocument();
    expect(INSIDE_FIELD_NOTICE).toBe(
      "Made-up data only. Our server receives the raw text, masks the detected identifiers and keeps the token mapping; only the masked text reaches a model in the United States. Identifiers it misses are sent as typed. Names and addresses are not masked.",
    );
  });

  it("empty state: Run is disabled and the footer reads 'Nothing to detect yet'", () => {
    render(<Field {...baseProps({ value: "" })} />);
    expect(screen.getByRole("button", { name: /^run$/i })).toBeDisabled();
    expect(screen.getByText(/nothing to detect yet/i)).toBeInTheDocument();
  });

  it("typing: counts code points not UTF-16 units and the footer reads '0 detected'", () => {
    render(<Field {...baseProps({ value: "PAN 👨‍👩‍👧 हिंदी" })} />);
    const text = "PAN 👨‍👩‍👧 हिंदी";
    const codePoints = Array.from(text).length;
    expect(screen.getByTestId("field-charcount")).toHaveTextContent(
      `${codePoints} / ${MAX_TEXT_LENGTH}`,
    );
    expect(screen.getByText(/^0 detected$/i)).toBeInTheDocument();
  });

  it("at the cap: counter takes the stamp class and rejects extra input via maxLength", () => {
    const value = "a".repeat(MAX_TEXT_LENGTH);
    render(<Field {...baseProps({ value })} />);
    const counter = screen.getByTestId("field-charcount");
    expect(counter).toHaveTextContent(`${MAX_TEXT_LENGTH} / ${MAX_TEXT_LENGTH}`);
    expect(counter.className).toMatch(/at-cap/);
    const textarea = screen.getByRole("textbox");
    expect(textarea).toHaveAttribute("maxLength", String(MAX_TEXT_LENGTH));
  });

  it("prefilled: clicking an example button calls onUseExample with that example", async () => {
    const onUseExample = vi.fn();
    render(<Field {...baseProps({ onUseExample })} />);
    await userEvent.setup().click(screen.getByRole("button", { name: EXAMPLES[0].label }));
    expect(onUseExample).toHaveBeenCalledWith(EXAMPLES[0]);
  });

  it("toggling the model checkbox calls onToggleModel", async () => {
    const onToggleModel = vi.fn();
    render(<Field {...baseProps({ value: "hello", onToggleModel })} />);
    await userEvent.setup().click(screen.getByRole("checkbox", { name: /ask the model/i }));
    expect(onToggleModel).toHaveBeenCalledWith(true);
  });

  it("pressing Run calls onRun", async () => {
    const onRun = vi.fn();
    render(<Field {...baseProps({ value: "hello", onRun })} />);
    await userEvent.setup().click(screen.getByRole("button", { name: /^run$/i }));
    expect(onRun).toHaveBeenCalledTimes(1);
  });

  it("loading: Run is disabled and the footer reads 'Masking...'", () => {
    render(<Field {...baseProps({ value: "hello", state: { kind: "loading" } })} />);
    expect(screen.getByRole("button", { name: /^run$/i })).toBeDisabled();
    expect(screen.getByText(/masking/i)).toBeInTheDocument();
  });

  it("success: detection footer lists the count, types and offsets; token chip renders", () => {
    render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: {
            kind: "success",
            response: SUCCESS_RESPONSE,
            submittedText: "My PAN is ABCPE1234F",
          },
        })}
      />,
    );
    expect(screen.getByText(/1 detected/i)).toBeInTheDocument();
    const detectionList = screen.getByText(/1 detected/i).parentElement!;
    expect(detectionList).toHaveTextContent("PAN");
    expect(detectionList).toHaveTextContent("10-20");
    expect(screen.getByText("<PAN_1>")).toBeInTheDocument();
    expect(screen.getByText("I noticed ABCPE1234F.")).toBeInTheDocument();
  });

  it("token chip slices the submitted text, even after the live textarea value changes", () => {
    render(
      <Field
        {...baseProps({
          value: "something completely different the user typed later",
          state: {
            kind: "success",
            response: SUCCESS_RESPONSE,
            submittedText: "My PAN is ABCPE1234F",
          },
        })}
      />,
    );
    expect(screen.getByText("ABCPE1234F")).toBeInTheDocument();
  });

  it("no identifiers without the model: caption reads '0 detected.' only", () => {
    render(
      <Field
        {...baseProps({
          value: "Hello world",
          useModel: false,
          state: {
            kind: "no_identifiers",
            response: NO_HITS_RESPONSE,
            submittedText: "Hello world",
            useModel: false,
          },
        })}
      />,
    );
    const caption = screen.getByText(/^0 detected\.?$/);
    expect(caption).toBeInTheDocument();
    expect(
      screen.queryByText(/passed to the model unchanged/i),
    ).not.toBeInTheDocument();
    expect(screen.queryByText(/Hi\./)).not.toBeInTheDocument();
  });

  it("no identifiers with the model: caption adds the sentence and the restored reply shows below", () => {
    render(
      <Field
        {...baseProps({
          value: "Hello world",
          useModel: true,
          state: {
            kind: "no_identifiers",
            response: NO_HITS_RESPONSE,
            submittedText: "Hello world",
            useModel: true,
          },
        })}
      />,
    );
    expect(
      screen.getByText(
        /0 detected\. The message was passed to the model unchanged/i,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Hi.")).toBeInTheDocument();
  });

  it("no identifiers with the model and a model error: shows the banner in place of a reply", () => {
    render(
      <Field
        {...baseProps({
          value: "Hello world",
          useModel: true,
          state: {
            kind: "no_identifiers",
            response: { ...NO_HITS_RESPONSE, model_error: "model_timeout", reply_restored: null, reply_masked: null },
            submittedText: "Hello world",
            useModel: true,
          },
        })}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "The model took too long to reply.",
    );
  });

  it("model off: shows masked text card and does not carry the 'Model is off' note", () => {
    render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: {
            kind: "model_off",
            response: MODEL_OFF_RESPONSE,
            submittedText: "My PAN is ABCPE1234F",
          },
        })}
      />,
    );
    expect(screen.getByText("My PAN is <PAN_1>")).toBeInTheDocument();
    expect(
      screen.queryByText(/model is off in this environment/i),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^run$/i })).toBeEnabled();
  });

  it("model error (model_timeout): banner reads 'The model took too long to reply'", () => {
    render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: {
            kind: "model_error",
            response: MODEL_ERROR_RESPONSE,
            submittedText: "My PAN is ABCPE1234F",
            reason: "model_timeout",
          },
        })}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "The model took too long to reply.",
    );
    expect(screen.getByText("My PAN is <PAN_1>")).toBeInTheDocument();
  });

  it("model error (model_error): banner reads 'The model could not reply'", () => {
    render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: {
            kind: "model_error",
            response: MODEL_ERROR_RESPONSE,
            submittedText: "My PAN is ABCPE1234F",
            reason: "model_error",
          },
        })}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "The model could not reply.",
    );
  });

  it("model error (model_limit): banner explains the daily model budget", () => {
    render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: {
            kind: "model_error",
            response: { ...MODEL_ERROR_RESPONSE, model_error: "model_limit" },
            submittedText: "My PAN is ABCPE1234F",
            reason: "model_limit",
          },
        })}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "The demo's daily model budget is spent. Masking still works; come back tomorrow for a model reply.",
    );
    expect(screen.getByText("My PAN is <PAN_1>")).toBeInTheDocument();
  });

  it("model error (throttle_failed): banner explains the counter store failure", () => {
    render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: {
            kind: "model_error",
            response: { ...MODEL_ERROR_RESPONSE, model_error: "throttle_failed" },
            submittedText: "My PAN is ABCPE1234F",
            reason: "throttle_failed",
          },
        })}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "We could not reach the rate-limit counter, so the model was not called. Your text was still masked.",
    );
  });

  it("throttled (rate_limited): minute banner, Run disabled, cooldown counter renders", () => {
    render(
      <Field
        {...baseProps({
          value: "hello",
          state: { kind: "throttled", cooldownSeconds: 30, reason: "rate_limited" },
        })}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Too many runs in a short time. Wait a moment, then try again.",
    );
    expect(screen.getByRole("button", { name: /^run$/i })).toBeDisabled();
    expect(screen.getByTestId("field-cooldown")).toHaveTextContent("30");
  });

  it("throttled (daily_limit): day banner, Run disabled, no cooldown counter", () => {
    render(
      <Field
        {...baseProps({
          value: "hello",
          state: { kind: "throttled", cooldownSeconds: 30, reason: "daily_limit" },
        })}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "The demo's daily limit for this connection is used up. Come back tomorrow.",
    );
    expect(screen.getByRole("button", { name: /^run$/i })).toBeDisabled();
    expect(screen.queryByTestId("field-cooldown")).toBeNull();
  });

  it("request failed: banner and input preserved", () => {
    render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: { kind: "request_failed" },
        })}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "The request did not reach the server. Check the network and try again.",
    );
    expect(screen.getByRole("textbox")).toHaveValue("My PAN is ABCPE1234F");
  });

  it("offline: banner reads 'You are offline. Check the connection and try again.'", () => {
    render(
      <Field
        {...baseProps({
          value: "hello",
          state: { kind: "offline" },
        })}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "You are offline. Check the connection and try again.",
    );
  });

  it("overlay renders for a success run when the textarea still holds the submitted text", () => {
    render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: {
            kind: "success",
            response: SUCCESS_RESPONSE,
            submittedText: "My PAN is ABCPE1234F",
          },
        })}
      />,
    );
    expect(screen.getByTestId("identifier-overlay")).toBeInTheDocument();
  });

  it("overlay hides as soon as the textarea differs from the submitted text", () => {
    render(
      <Field
        {...baseProps({
          value: "something else",
          state: {
            kind: "success",
            response: SUCCESS_RESPONSE,
            submittedText: "My PAN is ABCPE1234F",
          },
        })}
      />,
    );
    expect(screen.queryByTestId("identifier-overlay")).not.toBeInTheDocument();
  });

  it("overlay is not shown during loading", () => {
    render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: { kind: "loading" },
        })}
      />,
    );
    expect(screen.queryByTestId("identifier-overlay")).not.toBeInTheDocument();
  });

  it("TokenChip carries a 'Copy token' button and writes the token to the clipboard when pressed", async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: {
            kind: "success",
            response: SUCCESS_RESPONSE,
            submittedText: "My PAN is ABCPE1234F",
          },
        })}
      />,
    );
    const copyButton = screen.getByRole("button", {
      name: /copy token <PAN_1>/i,
    });
    await user.click(copyButton);
    expect(writeText).toHaveBeenCalledWith("<PAN_1>");
  });

  it("hovering a TokenChip paints its matching overlay mark as active", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <Field
        {...baseProps({
          value: "My PAN is ABCPE1234F",
          state: {
            kind: "success",
            response: SUCCESS_RESPONSE,
            submittedText: "My PAN is ABCPE1234F",
          },
        })}
      />,
    );
    const chip = container.querySelector("[data-token-index='0']")!;
    await user.hover(chip as Element);
    const mark = container.querySelector("mark")!;
    expect(mark.className).toMatch(/identifier-mark--active/);
  });

  it("matches the Ledger board: one bordered box holds header, notice, textarea and footer; examples sit outside it", () => {
    const { container } = render(<Field {...baseProps({ value: "My PAN is ABCPE1234F" })} />);
    const box = container.querySelector("[data-testid='field-box']");
    expect(box, "expected a bordered .field-box container").not.toBeNull();
    expect(box).toContainElement(screen.getByTestId("field-charcount"));
    expect(box).toContainElement(screen.getByText(INSIDE_FIELD_NOTICE));
    expect(box).toContainElement(screen.getByRole("textbox"));
    expect(box).toContainElement(screen.getByRole("button", { name: /^run$/i }));
    expect(box).toContainElement(screen.getByRole("checkbox", { name: /ask the model/i }));

    const examples = container.querySelector(".field-examples");
    expect(examples, "expected an examples row").not.toBeNull();
    expect(box!.contains(examples!)).toBe(false);
  });
});
