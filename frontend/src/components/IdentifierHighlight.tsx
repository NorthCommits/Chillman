import { useEffect, useRef } from "react";
import type { PlaygroundDetection } from "../api";
import "./IdentifierHighlight.css";

export interface IdentifierHighlightProps {
  text: string;
  detections: readonly PlaygroundDetection[];
  scrollTop: number;
  scrollLeft: number;
  activeIndex: number | null;
  width: number | null;
}

interface Segment {
  kind: "text" | "mark";
  content: string;
  start?: number;
  end?: number;
}

function buildSegments(text: string, detections: readonly PlaygroundDetection[]): Segment[] {
  const chars = Array.from(text);
  const sorted = [...detections].sort((a, b) => a.start - b.start);
  const segments: Segment[] = [];
  let cursor = 0;
  for (const detection of sorted) {
    if (detection.start > cursor) {
      segments.push({
        kind: "text",
        content: chars.slice(cursor, detection.start).join(""),
      });
    }
    segments.push({
      kind: "mark",
      content: chars.slice(detection.start, detection.end).join(""),
      start: detection.start,
      end: detection.end,
    });
    cursor = detection.end;
  }
  if (cursor < chars.length) {
    segments.push({ kind: "text", content: chars.slice(cursor).join("") });
  }
  return segments;
}

export default function IdentifierHighlight({
  text,
  detections,
  scrollTop,
  scrollLeft,
  activeIndex,
  width,
}: IdentifierHighlightProps) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    ref.current.scrollTop = scrollTop;
    ref.current.scrollLeft = scrollLeft;
  }, [scrollTop, scrollLeft]);

  const segments = buildSegments(text, detections);
  let markIndex = 0;
  const style = width !== null ? { width: `${width}px` } : undefined;

  return (
    <div
      ref={ref}
      className="identifier-highlight"
      aria-hidden="true"
      data-testid="identifier-overlay"
      style={style}
    >
      {segments.map((segment, i) => {
        if (segment.kind === "text") {
          return <span key={i}>{segment.content}</span>;
        }
        const index = markIndex;
        markIndex += 1;
        const className =
          activeIndex === index
            ? "identifier-mark identifier-mark--active"
            : "identifier-mark";
        return (
          <mark
            key={i}
            className={className}
            data-offset-start={segment.start}
            data-offset-end={segment.end}
            data-detection-index={index}
          >
            {segment.content}
          </mark>
        );
      })}
    </div>
  );
}
