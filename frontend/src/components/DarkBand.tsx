import { useRef, useState } from "react";
import {
  useInView,
  usePrefersReducedMotion,
  useSignaturePhases,
} from "../lib/useSignaturePhases";
import LiveLine, { currentVariantFor } from "./LiveLine";
import "./DarkBand.css";

export type StoryboardState = "before" | "passing" | "after";

export interface StoryboardSpan {
  kind: "text" | "identifier";
  text: string;
  token?: string;
}

export const EXAMPLE_CAPTION = "Example";

export const EXAMPLE_SPANS: readonly StoryboardSpan[] = [
  { kind: "text", text: "My PAN is " },
  { kind: "identifier", text: "ABCPE1234F", token: "<PAN_1>" },
  { kind: "text", text: " and my phone is " },
  { kind: "identifier", text: "9876543210", token: "<PHONE_1>" },
  { kind: "text", text: "." },
];

export const FRAME_CAPTIONS: Record<StoryboardState, string> = {
  before: "Before: as typed",
  passing: "Passing: our server finds identifiers",
  after: "After: tokens in place",
};

export interface StoryboardFrameProps {
  state: StoryboardState;
  caption: string;
  spans: readonly StoryboardSpan[];
}

export function StoryboardFrame({
  state,
  caption,
  spans,
}: StoryboardFrameProps) {
  return (
    <figure
      className={`storyboard-frame storyboard-frame--${state}`}
      data-testid={`storyboard-frame-${state}`}
    >
      <p className="storyboard-frame-sentence">
        <StoryboardSentence spans={spans} state={state} />
      </p>
      <figcaption className="storyboard-frame-caption">{caption}</figcaption>
    </figure>
  );
}

interface StoryboardSentenceProps {
  spans: readonly StoryboardSpan[];
  state: StoryboardState;
}

function StoryboardSentence({ spans, state }: StoryboardSentenceProps) {
  return (
    <>
      {spans.map((span, index) => {
        if (span.kind === "text") {
          return <span key={index}>{span.text}</span>;
        }
        if (state === "after") {
          return (
            <mark
              key={index}
              className="storyboard-mark storyboard-mark--after"
            >
              {span.token ?? span.text}
            </mark>
          );
        }
        return (
          <mark
            key={index}
            className={`storyboard-mark storyboard-mark--${state}`}
          >
            {span.text}
          </mark>
        );
      })}
    </>
  );
}

export interface DarkBandProps {
  spans?: readonly StoryboardSpan[];
}

export default function DarkBand({ spans = EXAMPLE_SPANS }: DarkBandProps) {
  const liveRef = useRef<HTMLParagraphElement>(null);
  const [runId, setRunId] = useState(0);
  const reducedMotion = usePrefersReducedMotion();
  const inView = useInView(liveRef, { threshold: 1 });
  const cyclePhase = useSignaturePhases({
    enabled: inView && !reducedMotion,
    runId,
  });
  const phase = reducedMotion ? "hold" : cyclePhase;
  const variant = currentVariantFor(phase);
  const storyboardStates: readonly StoryboardState[] = [
    "before",
    "passing",
    "after",
  ];

  return (
    <section
      className="darkband"
      aria-labelledby="darkband-heading"
      data-testid="darkband"
    >
      <div className="darkband-inner">
        <div className="darkband-header">
          <h2 id="darkband-heading" className="darkband-heading">
            {EXAMPLE_CAPTION}
          </h2>
          {reducedMotion ? null : (
            <button
              type="button"
              className="darkband-replay"
              onClick={() => setRunId((n) => n + 1)}
            >
              Replay
            </button>
          )}
        </div>
        <p
          ref={liveRef}
          className={`darkband-live darkband-live--${variant}`}
          data-testid="darkband-live"
          data-phase={phase}
        >
          <LiveLine spans={spans} />
        </p>
        <div className="storyboard">
          {storyboardStates.map((state) => (
            <StoryboardFrame
              key={state}
              state={state}
              caption={FRAME_CAPTIONS[state]}
              spans={spans}
            />
          ))}
        </div>
      </div>
    </section>
  );
}
