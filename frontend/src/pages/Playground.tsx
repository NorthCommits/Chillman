import { useEffect, useState } from "react";
import DarkBand from "../components/DarkBand";
import ScrollSequence from "../components/ScrollSequence";
import Field from "../components/Field";
import type { FieldState, PrefilledExample } from "../components/Field";
import PageHeader from "../components/PageHeader";
import { runPlayground } from "../api";
import "./Playground.css";

const DEFAULT_EXAMPLE = "My PAN is ABCPE1234F";

const HERO_H1 = "A screen between your customers' data and the model";

const HERO_LEAD =
  "Detected identifiers in English, Hindi and Hinglish become tokens before the model sees them. The reply comes back with the real values restored.";

const EXAMPLES: readonly PrefilledExample[] = [
  { label: "English PAN", text: DEFAULT_EXAMPLE },
  { label: "Hindi phone", text: "मेरा फोन 9876543210 है" },
  { label: "Hinglish UPI", text: "Mera UPI user@okhdfc hai" },
  { label: "Email address", text: "Contact me at user@example.com" },
] as const;

const THROTTLED_COOLDOWN_SECONDS = 30;

function isClearableOnEdit(state: FieldState): boolean {
  switch (state.kind) {
    case "idle":
    case "loading":
    case "throttled":
      return false;
    default:
      return true;
  }
}

export default function Playground() {
  const [text, setText] = useState(DEFAULT_EXAMPLE);
  const [useModel, setUseModel] = useState(true);
  const [fieldState, setFieldState] = useState<FieldState>({ kind: "idle" });

  useEffect(() => {
    if (fieldState.kind !== "throttled") return;
    if (fieldState.reason === "daily_limit") return;
    if (fieldState.cooldownSeconds <= 0) {
      setFieldState({ kind: "idle" });
      return;
    }
    const timer = window.setTimeout(() => {
      setFieldState({
        kind: "throttled",
        cooldownSeconds: fieldState.cooldownSeconds - 1,
        reason: fieldState.reason,
      });
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [fieldState]);

  function clearResultIfApplicable() {
    if (isClearableOnEdit(fieldState)) {
      setFieldState({ kind: "idle" });
    }
  }

  function handleTextChange(next: string) {
    setText(next);
    clearResultIfApplicable();
  }

  function handleUseExample(example: PrefilledExample) {
    setText(example.text);
    clearResultIfApplicable();
  }

  function handleToggleModel(next: boolean) {
    setUseModel(next);
    clearResultIfApplicable();
  }

  async function onRun() {
    const submittedText = text;
    const submittedUseModel = useModel;
    setFieldState({ kind: "loading" });
    const result = await runPlayground(submittedText, submittedUseModel);
    if (result.kind === "throttled") {
      setFieldState({
        kind: "throttled",
        cooldownSeconds:
          result.reason === "daily_limit" ? 0 : THROTTLED_COOLDOWN_SECONDS,
        reason: result.reason,
      });
      return;
    }
    if (result.kind === "error") {
      setFieldState({ kind: "request_failed" });
      return;
    }
    if (result.kind === "network_error") {
      setFieldState({ kind: navigator.onLine ? "request_failed" : "offline" });
      return;
    }
    const response = result.data;
    if (response.detections.length === 0) {
      setFieldState({
        kind: "no_identifiers",
        response,
        submittedText,
        useModel: submittedUseModel,
      });
      return;
    }
    if (response.model_error) {
      const reason =
        response.model_error === "model_timeout"
          ? "model_timeout"
          : response.model_error === "model_limit"
            ? "model_limit"
            : response.model_error === "throttle_failed"
              ? "throttle_failed"
              : "model_error";
      setFieldState({ kind: "model_error", response, submittedText, reason });
      return;
    }
    if (submittedUseModel && response.reply_restored !== null) {
      setFieldState({ kind: "success", response, submittedText });
      return;
    }
    setFieldState({ kind: "model_off", response, submittedText });
  }

  return (
    <>
      <article className="playground page-content">
        <PageHeader title={HERO_H1} />
        <p className="playground-lead">{HERO_LEAD}</p>
        <Field
          value={text}
          onChange={handleTextChange}
          examples={EXAMPLES}
          onUseExample={handleUseExample}
          useModel={useModel}
          onToggleModel={handleToggleModel}
          onRun={onRun}
          state={fieldState}
        />
      </article>
      <DarkBand />
      <article className="page-content">
        <ScrollSequence />
      </article>
    </>
  );
}
