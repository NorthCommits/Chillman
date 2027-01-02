import type { SignaturePhase } from "../lib/useSignaturePhases";
import type { StoryboardSpan } from "./DarkBand";

export interface LiveLineProps {
  spans: readonly StoryboardSpan[];
}

export default function LiveLine({ spans }: LiveLineProps) {
  return (
    <>
      {spans.map((span, index) => {
        if (span.kind === "text") {
          return <span key={index}>{span.text}</span>;
        }
        return (
          <span key={index} className="live-identifier">
            <mark className="live-identifier-before" data-variant="before">
              {span.text}
            </mark>
            <mark className="live-identifier-passing" data-variant="passing">
              <span className="live-identifier-glyphs">{span.text}</span>
              <span className="live-identifier-strip live-identifier-strip--top" />
              <span className="live-identifier-strip live-identifier-strip--bottom" />
            </mark>
            <mark className="live-identifier-after" data-variant="after">
              {span.token ?? span.text}
            </mark>
            <span className="live-identifier-widest" aria-hidden="true">
              {widestText(span)}
            </span>
          </span>
        );
      })}
    </>
  );
}

function widestText(span: StoryboardSpan): string {
  if (span.kind !== "identifier") return "";
  const token = span.token ?? "";
  return span.text.length >= token.length ? span.text : token;
}

export function currentVariantFor(
  phase: SignaturePhase,
): "before" | "passing" | "after" {
  if (phase === "before") return "before";
  if (phase === "passing") return "passing";
  return "after";
}
