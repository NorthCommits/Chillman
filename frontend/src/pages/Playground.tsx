import { useState } from "react";
import type { FormEvent } from "react";
import PageHeader from "../components/PageHeader";
import { runPlayground } from "../api";
import type { PlaygroundResponse } from "../api";

const EXAMPLE_TEXT = "My PAN is ABCPE1234F";
const MAX_TEXT_LENGTH = 1000;

const NOTICE =
  "Use made-up data only. Masked text is sent to a model in the United States. " +
  "Names and addresses are not masked by the detector.";

type RunState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "ok"; input: string; response: PlaygroundResponse }
  | { kind: "throttled" }
  | { kind: "error"; status: number }
  | { kind: "network_error" };

export default function Playground() {
  const [text, setText] = useState(EXAMPLE_TEXT);
  const [useModel, setUseModel] = useState(false);
  const [state, setState] = useState<RunState>({ kind: "idle" });

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setState({ kind: "loading" });
    const result = await runPlayground(text, useModel);
    if (result.kind === "ok") {
      setState({ kind: "ok", input: text, response: result.data });
    } else {
      setState(result);
    }
  }

  const ok = state.kind === "ok" ? state : null;
  const reply = ok?.response;

  return (
    <main>
      <PageHeader title="Chilman Playground" />
      <p role="note">{NOTICE}</p>

      <form onSubmit={onSubmit}>
        <label htmlFor="pg-text">Your text</label>
        <textarea
          id="pg-text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={4}
          maxLength={MAX_TEXT_LENGTH}
        />
        <label>
          <input
            type="checkbox"
            checked={useModel}
            onChange={(e) => setUseModel(e.target.checked)}
          />
          Ask the model
        </label>
        <button type="submit" disabled={state.kind === "loading"}>
          Run
        </button>
        {state.kind === "loading" && <span role="status">Running...</span>}
      </form>

      {state.kind === "throttled" && (
        <p role="alert">Too many requests, try again shortly</p>
      )}
      {state.kind === "error" && (
        <p role="alert">Request failed ({state.status})</p>
      )}
      {state.kind === "network_error" && (
        <p role="alert">Network error. Please try again.</p>
      )}

      {ok && (
        <section>
          <h2>Your input</h2>
          <pre>{ok.input}</pre>

          <h2>Masked text</h2>
          <pre>{reply!.masked_text}</pre>

          {reply!.model_error && (
            <p role="alert">
              The model call failed ({reply!.model_error}); here is the masked
              prompt.
            </p>
          )}

          {reply!.reply_masked !== null && (
            <>
              <h2>Model reply (masked)</h2>
              <pre>{reply!.reply_masked}</pre>
            </>
          )}

          {reply!.reply_restored !== null && (
            <>
              <h2>Model reply (restored)</h2>
              <pre>{reply!.reply_restored}</pre>
            </>
          )}
        </section>
      )}
    </main>
  );
}
