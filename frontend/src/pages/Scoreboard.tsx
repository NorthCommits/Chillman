import { useEffect, useState } from "react";
import PageHeader from "../components/PageHeader";
import type { BenchmarkResults, DetectorResult } from "../results";

type State =
  | { kind: "loading" }
  | { kind: "missing" }
  | { kind: "invalid" }
  | { kind: "ok"; data: BenchmarkResults };

function formatPercent(value: number | null): string {
  if (value === null) return "-";
  return `${(value * 100).toFixed(2)}%`;
}

function formatMs(value: number | null): string {
  if (value === null) return "-";
  return `${value.toFixed(2)} ms`;
}

function formatCost(value: number | null): string {
  if (value === null) return "-";
  return `$${value.toFixed(2)}`;
}

function isBenchmarkResults(value: unknown): value is BenchmarkResults {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return (
    typeof v.generated_at === "string" &&
    typeof v.split === "string" &&
    typeof v.sample_count === "number" &&
    typeof v.dataset_sha256 === "string" &&
    Array.isArray(v.detectors)
  );
}

function DetectorSection({ detector }: { detector: DetectorResult }) {
  if (detector.status === "not_run") {
    return (
      <section aria-label={detector.name}>
        <h3>
          {detector.name} (not_run)
        </h3>
        <p>{detector.reason}</p>
      </section>
    );
  }
  return (
    <section aria-label={detector.name}>
      <h3>
        {detector.name} (ran)
      </h3>
      <ul>
        <li>Recall: {formatPercent(detector.recall)}</li>
        <li>Recall (any type): {formatPercent(detector.recall_any_type)}</li>
        <li>
          Recall (supported types):{" "}
          {formatPercent(detector.recall_supported_types)}
        </li>
        <li>Precision: {formatPercent(detector.precision)}</li>
        <li>False alarms: {detector.false_alarms}</li>
        <li>Clean messages flagged: {detector.clean_messages_flagged}</li>
        <li>Latency p50: {formatMs(detector.latency_ms_p50)}</li>
        <li>Latency p95: {formatMs(detector.latency_ms_p95)}</li>
        <li>Cost per 1000: {formatCost(detector.cost_per_1000_usd)}</li>
      </ul>
      <p>
        Latency is not comparable between local and API detectors.
      </p>
      {detector.by_type.length > 0 && (
        <>
          <h4>By type</h4>
          <ul>
            {detector.by_type.map((row) => (
              <li key={row.identifier_type}>
                {row.identifier_type} (gold {row.gold}, caught {row.caught}):{" "}
                {row.supported ? formatPercent(row.recall) : "unsupported"}
              </li>
            ))}
          </ul>
        </>
      )}
      {detector.by_language.length > 0 && (
        <>
          <h4>By language</h4>
          <ul>
            {detector.by_language.map((row) => (
              <li key={row.language}>
                {row.language} (gold {row.gold}, caught {row.caught}):{" "}
                {formatPercent(row.recall)}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

export default function Scoreboard() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    (async () => {
      let response: Response;
      try {
        response = await fetch("/results.json");
      } catch {
        if (!cancelled) setState({ kind: "missing" });
        return;
      }
      if (!response.ok) {
        if (!cancelled) setState({ kind: "missing" });
        return;
      }
      const contentType = response.headers.get("content-type") ?? "";
      const text = await response.text();
      if (contentType.includes("text/html") || text.trimStart().startsWith("<")) {
        if (!cancelled) setState({ kind: "missing" });
        return;
      }
      let body: unknown;
      try {
        body = JSON.parse(text);
      } catch {
        if (!cancelled) setState({ kind: "invalid" });
        return;
      }
      if (!isBenchmarkResults(body)) {
        if (!cancelled) setState({ kind: "invalid" });
        return;
      }
      if (!cancelled) setState({ kind: "ok", data: body });
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (state.kind === "loading") {
    return (
      <main>
        <PageHeader title="Chilman Scoreboard" />
        <p role="status">Loading...</p>
      </main>
    );
  }

  if (state.kind === "missing") {
    return (
      <main>
        <PageHeader title="Chilman Scoreboard" />
        <p>Results not published yet</p>
      </main>
    );
  }

  if (state.kind === "invalid") {
    return (
      <main>
        <PageHeader title="Chilman Scoreboard" />
        <p>Results could not be read</p>
      </main>
    );
  }

  const { data } = state;
  const generatedLocal = new Date(data.generated_at).toLocaleString();
  const shortSha = data.dataset_sha256.slice(0, 12);

  return (
    <main>
      <PageHeader title="Chilman Scoreboard" />
      <p>
        Split: {data.split} | Samples: {data.sample_count} | Generated:{" "}
        {generatedLocal} | Dataset: {shortSha}
      </p>
      {data.detectors.map((detector) => (
        <DetectorSection key={detector.name} detector={detector} />
      ))}
    </main>
  );
}
