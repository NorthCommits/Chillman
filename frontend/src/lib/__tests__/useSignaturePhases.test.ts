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

  it("exports the before/passing/after split that totals 900 ms", () => {
    const total =
      SIGNATURE_DURATIONS.before +
      SIGNATURE_DURATIONS.passing +
      SIGNATURE_DURATIONS.after;
    expect(total).toBe(900);
    expect(SIGNATURE_DURATIONS.before).toBe(180);
    expect(SIGNATURE_DURATIONS.passing).toBe(495);
    expect(SIGNATURE_DURATIONS.after).toBe(225);
  });

  it("stays in hold when enabled is false", () => {
    const { result } = renderHook(() =>
      useSignaturePhases({ enabled: false }),
    );
    expect(result.current).toBe("hold");
    act(() => {
      vi.advanceTimersByTime(2000);
    });
    expect(result.current).toBe("hold");
  });

  it("walks before, passing, after, hold at the declared times when enabled", () => {
    const { result } = renderHook(() =>
      useSignaturePhases({ enabled: true }),
    );
    expect(result.current).toBe("before");
    act(() => {
      vi.advanceTimersByTime(179);
    });
    expect(result.current).toBe("before");
    act(() => {
      vi.advanceTimersByTime(2);
    });
    expect(result.current).toBe("passing");
    act(() => {
      vi.advanceTimersByTime(493);
    });
    expect(result.current).toBe("passing");
    act(() => {
      vi.advanceTimersByTime(3);
    });
    expect(result.current).toBe("after");
    act(() => {
      vi.advanceTimersByTime(222);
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
      vi.advanceTimersByTime(1000);
    });
    expect(result.current).toBe("hold");
    rerender({ runId: 1 });
    expect(result.current).toBe("before");
    act(() => {
      vi.advanceTimersByTime(900);
    });
    expect(result.current).toBe("hold");
  });

  it("goes straight to hold when enabled flips from true to false mid-run", () => {
    const { result, rerender } = renderHook(
      (props: { enabled: boolean }) => useSignaturePhases(props),
      { initialProps: { enabled: true } },
    );
    act(() => {
      vi.advanceTimersByTime(300);
    });
    expect(result.current).toBe("passing");
    rerender({ enabled: false });
    expect(result.current).toBe("hold");
  });
});
