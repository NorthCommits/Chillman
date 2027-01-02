import type { ChangeEvent } from "react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { PlaygroundDetection, PlaygroundResponse } from "../api";
import IdentifierHighlight from "./IdentifierHighlight";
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
  | {
      kind: "success";
      response: PlaygroundResponse;
      submittedText: string;
    }
  | {
      kind: "no_identifiers";
      response: PlaygroundResponse;
      submittedText: string;
      useModel: boolean;
    }
  | {
      kind: "model_off";
      response: PlaygroundResponse;
      submittedText: string;
    }
  | {
      kind: "model_error";
      response: PlaygroundResponse;
      submittedText: string;
      reason: "model_timeout" | "model_error" | "model_limit" | "throttle_failed";
    }
  | { kind: "throttled"; cooldownSeconds: number; reason: "rate_limited" | "daily_limit" }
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

const MODEL_ERROR_COPY: Record<
  "model_timeout" | "model_error" | "model_limit" | "throttle_failed",
  string
> = {
  model_timeout: "The model took too long to reply.",
  model_error: "The model could not reply.",
  model_limit:
    "The demo's daily model budget is spent. Masking still works; come back tomorrow for a model reply.",
  throttle_failed:
    "We could not reach the rate-limit counter, so the model was not called. Your text was still masked.",
};

function codePointLength(value: string): number {
  return Array.from(value).length;
}

function footerCopy(state: FieldState, value: string): string {
  switch (state.kind) {
    case "loading":
      return "Masking...";
    case "success":
    case "model_off":
    case "model_error":
      return `${state.response.detections.length} detected`;
    case "no_identifiers":
      return state.useModel
        ? "0 detected. The message was passed to the model unchanged."
        : "0 detected.";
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
      return state.reason === "daily_limit"
        ? "The demo's daily limit for this connection is used up. Come back tomorrow."
        : "Too many runs in a short time. Wait a moment, then try again.";
    case "request_failed":
      return "The request did not reach the server. Check the network and try again.";
    case "offline":
      return "You are offline. Check the connection and try again.";
    case "model_error":
      return MODEL_ERROR_COPY[state.reason];
    case "no_identifiers":
      if (state.useModel && state.response.model_error) {
        const raw = state.response.model_error;
        const reason =
          raw === "model_timeout" ||
          raw === "model_limit" ||
          raw === "throttle_failed"
            ? raw
            : "model_error";
        return MODEL_ERROR_COPY[reason];
      }
      return null;
    default:
      return null;
  }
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

function submittedTextFor(state: FieldState, fallback: string): string {
  if (
    state.kind === "success" ||
    state.kind === "no_identifiers" ||
    state.kind === "model_off" ||
    state.kind === "model_error"
  ) {
    return state.submittedText;
  }
  return fallback;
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

  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const [overlayScroll, setOverlayScroll] = useState({ top: 0, left: 0 });
  const [overlayWidth, setOverlayWidth] = useState<number | null>(null);
  const [activeDetection, setActiveDetection] = useState<number | null>(null);

  useLayoutEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    setOverlayWidth(el.clientWidth);
  }, [value]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      setOverlayWidth(el.clientWidth);
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const count = codePointLength(value);
  const atCap = count >= MAX_TEXT_LENGTH;
  const banner = bannerFor(state);
  const maskedResponse = maskedSurfaceResponse(state);
  const submittedText = submittedTextFor(state, value);
  const overlayActive =
    maskedResponse !== null &&
    maskedResponse.detections.length > 0 &&
    value === submittedText;
  const showNoIdReply =
    state.kind === "no_identifiers" &&
    state.useModel &&
    !state.response.model_error &&
    state.response.reply_restored !== null;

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
      <div className="field-box" data-testid="field-box">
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

        <div className="field-textarea-wrap">
          {overlayActive && maskedResponse ? (
            <IdentifierHighlight
              text={submittedText}
              detections={maskedResponse.detections}
              scrollTop={overlayScroll.top}
              scrollLeft={overlayScroll.left}
              activeIndex={activeDetection}
              width={overlayWidth}
            />
          ) : null}
          <textarea
            ref={textareaRef}
            id="field-textarea"
            className="field-textarea"
            value={value}
            onChange={handleTextareaChange}
            onScroll={(event) =>
              setOverlayScroll({
                top: event.currentTarget.scrollTop,
                left: event.currentTarget.scrollLeft,
              })
            }
            maxLength={MAX_TEXT_LENGTH}
            rows={5}
            spellCheck={false}
          />
        </div>

        <div className="field-footer" role="status" aria-live="polite">
          <div className="field-footer-detections-row">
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
          <div className="field-footer-controls">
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
        </div>
      </div>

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

      {banner ? (
        <div className="field-banner" role="alert">
          {banner}
          {state.kind === "throttled" && state.reason === "rate_limited" ? (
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

      {maskedResponse ? (
        <div className="field-reply">
          <div className="field-reply-card">
            <h2 className="field-reply-title">Masked text</h2>
            <pre className="field-reply-pre">{maskedResponse.masked_text}</pre>
          </div>
          {state.kind === "success" && maskedResponse.reply_restored ? (
            <div className="field-reply-card">
              <h2 className="field-reply-title">Reply (restored)</h2>
              <p className="field-reply-text">{maskedResponse.reply_restored}</p>
            </div>
          ) : null}
          {maskedResponse.detections.length > 0 ? (
            <ul className="field-tokens" aria-label="Detected identifiers">
              {maskedResponse.detections.map((detection, index) => (
                <TokenChip
                  key={`${detection.start}-${detection.end}`}
                  detection={detection}
                  source={submittedText}
                  index={index}
                  isActive={activeDetection === index}
                  onActivate={() => setActiveDetection(index)}
                  onDeactivate={() => setActiveDetection(null)}
                />
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      {showNoIdReply && state.kind === "no_identifiers" ? (
        <div className="field-reply">
          <div className="field-reply-card">
            <h2 className="field-reply-title">Reply</h2>
            <p className="field-reply-text">{state.response.reply_restored}</p>
          </div>
        </div>
      ) : null}
    </section>
  );
}

interface TokenChipProps {
  detection: PlaygroundDetection;
  source: string;
  index: number;
  isActive: boolean;
  onActivate: () => void;
  onDeactivate: () => void;
}

function TokenChip({
  detection,
  source,
  index,
  isActive,
  onActivate,
  onDeactivate,
}: TokenChipProps) {
  const raw = Array.from(source).slice(detection.start, detection.end).join("");
  async function onCopy() {
    if (!navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(detection.token);
    } catch {
      return;
    }
  }
  return (
    <li
      className={`field-token${isActive ? " field-token--active" : ""}`}
      data-token-index={index}
      onMouseEnter={onActivate}
      onMouseLeave={onDeactivate}
      onFocus={onActivate}
      onBlur={onDeactivate}
      tabIndex={0}
    >
      <span className="field-token-offsets">
        {detection.start}-{detection.end}
      </span>
      <span className="field-token-raw">{raw}</span>
      <span className="field-token-mono">{detection.token}</span>
      <button
        type="button"
        className="field-token-copy"
        aria-label={`Copy token ${detection.token}`}
        onClick={onCopy}
      >
        Copy token
      </button>
    </li>
  );
}
