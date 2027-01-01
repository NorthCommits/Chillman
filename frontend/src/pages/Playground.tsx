import { useEffect, useState } from "react";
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

export default function Playground() {
  const [text, setText] = useState(DEFAULT_EXAMPLE);
  const [useModel, setUseModel] = useState(false);
  const [fieldState, setFieldState] = useState<FieldState>({ kind: "idle" });

  useEffect(() => {
    if (fieldState.kind !== "throttled") return;
    if (fieldState.cooldownSeconds <= 0) {
      setFieldState({ kind: "idle" });
      return;
    }
    const timer = window.setTimeout(() => {
      setFieldState({
        kind: "throttled",
        cooldownSeconds: fieldState.cooldownSeconds - 1,
      });
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [fieldState]);

  async function onRun() {
    setFieldState({ kind: "loading" });
    const result = await runPlayground(text, useModel);
    if (result.kind === "throttled") {
      setFieldState({
        kind: "throttled",
        cooldownSeconds: THROTTLED_COOLDOWN_SECONDS,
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
      setFieldState({ kind: "no_identifiers", response });
      return;
    }
    if (response.model_error) {
      const reason =
        response.model_error === "model_timeout" ? "model_timeout" : "model_error";
      setFieldState({ kind: "model_error", response, reason });
      return;
    }
    if (useModel && response.reply_restored !== null) {
      setFieldState({ kind: "success", response });
      return;
    }
    setFieldState({ kind: "model_off", response });
  }

  return (
    <article className="playground">
      <PageHeader title={HERO_H1} />
      <p className="playground-lead">{HERO_LEAD}</p>
      <Field
        value={text}
        onChange={setText}
        examples={EXAMPLES}
        onUseExample={(example) => setText(example.text)}
        useModel={useModel}
        onToggleModel={setUseModel}
        onRun={onRun}
        state={fieldState}
      />
    </article>
  );
}
