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

const FRAME_CAPTIONS: Record<StoryboardState, string> = {
  before: "Before: raw identifiers",
  passing: "Passing: masked in flight",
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
        <Sentence spans={spans} state={state} />
      </p>
      <figcaption className="storyboard-frame-caption">{caption}</figcaption>
    </figure>
  );
}

interface SentenceProps {
  spans: readonly StoryboardSpan[];
  state: StoryboardState;
}

function Sentence({ spans, state }: SentenceProps) {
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
  const effectiveSpans = resolveSpans(spans);
  return (
    <section
      className="darkband"
      aria-labelledby="darkband-heading"
      data-testid="darkband"
    >
      <div className="darkband-inner">
        <h2 id="darkband-heading" className="darkband-heading">
          {EXAMPLE_CAPTION}
        </h2>
        <p className="darkband-live" data-testid="darkband-live">
          <Sentence spans={effectiveSpans} state="after" />
        </p>
        <div className="storyboard">
          <StoryboardFrame
            state="before"
            caption={FRAME_CAPTIONS.before}
            spans={effectiveSpans}
          />
          <StoryboardFrame
            state="passing"
            caption={FRAME_CAPTIONS.passing}
            spans={effectiveSpans}
          />
          <StoryboardFrame
            state="after"
            caption={FRAME_CAPTIONS.after}
            spans={effectiveSpans}
          />
        </div>
      </div>
    </section>
  );
}

function resolveSpans(
  spans: readonly StoryboardSpan[],
): readonly StoryboardSpan[] {
  if (typeof window === "undefined") return spans;
  const override = (
    window as unknown as { __DARKBAND_OVERRIDE__?: readonly StoryboardSpan[] }
  ).__DARKBAND_OVERRIDE__;
  if (override && Array.isArray(override)) return override;
  return spans;
}
