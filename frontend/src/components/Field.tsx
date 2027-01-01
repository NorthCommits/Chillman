import type { ChangeEvent } from "react";
import type { PlaygroundDetection, PlaygroundResponse } from "../api";
import "./Field.css";

export const MAX_TEXT_LENGTH = 1000;

export const INSIDE_FIELD_NOTICE =
  "Made-up data only. Our server receives the raw text, masks the detected identifiers and keeps the token mapping; only the masked text reaches a model in the United States. Identifiers it misses are sent as typed. Names and addresses are not masked.";

export interface PrefilledExample {
  label: string;
  text: string;
}

export type FieldState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "success"; response: PlaygroundResponse }
  | { kind: "no_identifiers"; response: PlaygroundResponse }
  | { kind: "model_off"; response: PlaygroundResponse }
  | {
      kind: "model_error";
      response: PlaygroundResponse;
      reason: "model_timeout" | "model_error";
    }
  | { kind: "throttled"; cooldownSeconds: number }
  | { kind: "request_failed" }
  | { kind: "offline" };

export interface FieldProps {
  value: string;
  onChange: (next: string) => void;
  examples: readonly PrefilledExample[];
  onUseExample: (example: PrefilledExample) => void;
  useModel: boolean;
  onToggleModel: (next: boolean) => void;
  onRun: () => void;
  state: FieldState;
}

const MODEL_ERROR_COPY: Record<"model_timeout" | "model_error", string> = {
  model_timeout: "The model took too long to reply.",
  model_error: "The model could not reply.",
};

function codePointLength(value: string): number {
  return Array.from(value).length;
}

function footerCopy(state: FieldState, value: string): string {
  switch (state.kind) {
    case "loading":
      return "Masking...";
    case "success":
      return `${state.response.detections.length} detected`;
    case "model_off":
    case "model_error":
      return `${state.response.detections.length} detected`;
    case "no_identifiers":
      return "0 detected. The message was passed to the model unchanged.";
    default:
      if (value.length === 0) return "Nothing to detect yet";
      return "0 detected";
  }
}

function runDisabled(state: FieldState, value: string): boolean {
  if (value.trim().length === 0) return true;
  return state.kind === "loading" || state.kind === "throttled";
}

function bannerFor(state: FieldState): string | null {
  switch (state.kind) {
    case "throttled":
      return "Too many runs in a short time. Wait a moment, then try again.";
    case "request_failed":
      return "The request did not reach the server. Check the network and try again.";
    case "offline":
      return "The request did not reach the server. Check the offline and try again.";
    case "model_error":
      return MODEL_ERROR_COPY[state.reason];
    default:
      return null;
  }
}

function hasMaskedSurface(state: FieldState): boolean {
  return (
    state.kind === "success" ||
    state.kind === "model_off" ||
    state.kind === "model_error"
  );
}

function maskedSurfaceResponse(state: FieldState): PlaygroundResponse | null {
  if (
    state.kind === "success" ||
    state.kind === "model_off" ||
    state.kind === "model_error"
  ) {
    return state.response;
  }
  return null;
}

export default function Field(props: FieldProps) {
  const {
    value,
    onChange,
    examples,
    onUseExample,
    useModel,
    onToggleModel,
    onRun,
    state,
  } = props;

  const count = codePointLength(value);
  const atCap = count >= MAX_TEXT_LENGTH;
  const banner = bannerFor(state);
  const maskedResponse = maskedSurfaceResponse(state);

  function handleTextareaChange(event: ChangeEvent<HTMLTextAreaElement>) {
    const next = event.target.value;
    if (codePointLength(next) > MAX_TEXT_LENGTH) {
      onChange(Array.from(next).slice(0, MAX_TEXT_LENGTH).join(""));
      return;
    }
    onChange(next);
  }

  return (
    <section className="field" aria-labelledby="field-label">
      <header className="field-header">
        <label className="field-label" id="field-label" htmlFor="field-textarea">
          Your text
        </label>
        <span
          className={`field-charcount${atCap ? " field-charcount--at-cap" : ""}`}
          data-testid="field-charcount"
          aria-live="polite"
        >
          {count} / {MAX_TEXT_LENGTH}
        </span>
      </header>

      <p className="field-notice">{INSIDE_FIELD_NOTICE}</p>

      <textarea
        id="field-textarea"
        className="field-textarea"
        value={value}
        onChange={handleTextareaChange}
        maxLength={MAX_TEXT_LENGTH}
        rows={5}
        spellCheck={false}
      />

      <div className="field-examples">
        <span className="field-examples-label">Prefilled examples:</span>
        {examples.map((example) => (
          <button
            key={example.label}
            type="button"
            className="field-example"
            onClick={() => onUseExample(example)}
          >
            {example.label}
          </button>
        ))}
      </div>

      <div className="field-controls">
        <label className="field-model">
          <input
            type="checkbox"
            checked={useModel}
            onChange={(event) => onToggleModel(event.target.checked)}
          />
          Ask the model
        </label>
        <button
          type="button"
          className="field-run"
          onClick={onRun}
          disabled={runDisabled(state, value)}
        >
          Run
        </button>
      </div>

      <div className="field-footer" role="status" aria-live="polite">
        <span className="field-footer-caption">{footerCopy(state, value)}</span>
        {maskedResponse && maskedResponse.detections.length > 0 ? (
          <ul className="field-footer-detections">
            {maskedResponse.detections.map((detection) => (
              <li key={`${detection.start}-${detection.end}`}>
                <span className="field-footer-type">{detection.identifier_type}</span>
                <span className="field-footer-offsets">
                  {detection.start}-{detection.end}
                </span>
              </li>
            ))}
          </ul>
        ) : null}
      </div>

      {banner ? (
        <div className="field-banner" role="alert">
          {banner}
          {state.kind === "throttled" ? (
            <span
              className="field-cooldown"
              data-testid="field-cooldown"
              aria-live="polite"
            >
              {state.cooldownSeconds}s
            </span>
          ) : null}
        </div>
      ) : null}

      {hasMaskedSurface(state) && maskedResponse ? (
        <div className="field-reply">
          <div className="field-reply-card">
            <h2 className="field-reply-title">Masked text</h2>
            <pre className="field-reply-pre">{maskedResponse.masked_text}</pre>
          </div>
          {state.kind === "model_off" ? (
            <p className="field-reply-note">
              Model is off in this environment. Masking still ran.
            </p>
          ) : null}
          {state.kind === "success" && maskedResponse.reply_restored ? (
            <div className="field-reply-card">
              <h2 className="field-reply-title">Reply (restored)</h2>
              <p className="field-reply-text">{maskedResponse.reply_restored}</p>
            </div>
          ) : null}
          {maskedResponse.detections.length > 0 ? (
            <ul className="field-tokens" aria-label="Detected identifiers">
              {maskedResponse.detections.map((detection) => (
                <TokenChip key={`${detection.start}-${detection.end}`} detection={detection} source={value} />
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

interface TokenChipProps {
  detection: PlaygroundDetection;
  source: string;
}

function TokenChip({ detection, source }: TokenChipProps) {
  const raw = Array.from(source).slice(detection.start, detection.end).join("");
  return (
    <li className="field-token">
      <span className="field-token-offsets">
        {detection.start}-{detection.end}
      </span>
      <span className="field-token-raw">{raw}</span>
      <span className="field-token-mono">{detection.token}</span>
    </li>
  );
}
