import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { act, renderHook } from "@testing-library/react";
import {
  SIGNATURE_DURATIONS,
  useSignaturePhases,
} from "../useSignaturePhases";

describe("useSignaturePhases", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("exports the before/passing/after split: 900, 1000, 600 ms (2500 ms total)", () => {
    expect(SIGNATURE_DURATIONS.before).toBe(900);
    expect(SIGNATURE_DURATIONS.passing).toBe(1000);
    expect(SIGNATURE_DURATIONS.after).toBe(600);
    const total =
      SIGNATURE_DURATIONS.before +
      SIGNATURE_DURATIONS.passing +
      SIGNATURE_DURATIONS.after;
    expect(total).toBe(2500);
  });

  it("initial phase is 'before' (never 'hold' or 'after'), so the reader never sees tokens before the run", () => {
    const { result } = renderHook(() =>
      useSignaturePhases({ enabled: false }),
    );
    expect(result.current).toBe("before");
    act(() => {
      vi.advanceTimersByTime(3000);
    });
    expect(result.current).toBe("before");
  });

  it("walks before, passing, after, hold at the declared times when enabled", () => {
    const { result } = renderHook(() =>
      useSignaturePhases({ enabled: true }),
    );
    expect(result.current).toBe("before");
    act(() => {
      vi.advanceTimersByTime(899);
    });
    expect(result.current).toBe("before");
    act(() => {
      vi.advanceTimersByTime(2);
    });
    expect(result.current).toBe("passing");
    act(() => {
      vi.advanceTimersByTime(998);
    });
    expect(result.current).toBe("passing");
    act(() => {
      vi.advanceTimersByTime(3);
    });
    expect(result.current).toBe("after");
    act(() => {
      vi.advanceTimersByTime(597);
    });
    expect(result.current).toBe("after");
    act(() => {
      vi.advanceTimersByTime(3);
    });
    expect(result.current).toBe("hold");
  });

  it("restarts from before when runId changes", () => {
    const { result, rerender } = renderHook(
      (props: { runId: number }) =>
        useSignaturePhases({ enabled: true, runId: props.runId }),
      { initialProps: { runId: 0 } },
    );
    act(() => {
      vi.advanceTimersByTime(2600);
    });
    expect(result.current).toBe("hold");
    rerender({ runId: 1 });
    expect(result.current).toBe("before");
    act(() => {
      vi.advanceTimersByTime(2500);
    });
    expect(result.current).toBe("hold");
  });

  it("resets back to before when enabled flips from true to false mid-run", () => {
    const { result, rerender } = renderHook(
      (props: { enabled: boolean }) => useSignaturePhases(props),
      { initialProps: { enabled: true } },
    );
    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(result.current).toBe("passing");
    rerender({ enabled: false });
    expect(result.current).toBe("before");
  });
});
