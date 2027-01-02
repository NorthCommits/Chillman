import { useEffect, useState } from "react";

export type SignaturePhase = "before" | "passing" | "after" | "hold";

export const SIGNATURE_DURATIONS = {
  before: 900,
  passing: 1000,
  after: 600,
} as const;

export interface UseSignaturePhasesOptions {
  enabled: boolean;
  runId?: number;
}

export function useSignaturePhases({
  enabled,
  runId = 0,
}: UseSignaturePhasesOptions): SignaturePhase {
  const [phase, setPhase] = useState<SignaturePhase>("before");

  useEffect(() => {
    if (!enabled) {
      setPhase("before");
      return;
    }
    setPhase("before");
    const t1 = window.setTimeout(
      () => setPhase("passing"),
      SIGNATURE_DURATIONS.before,
    );
    const t2 = window.setTimeout(
      () => setPhase("after"),
      SIGNATURE_DURATIONS.before + SIGNATURE_DURATIONS.passing,
    );
    const t3 = window.setTimeout(
      () => setPhase("hold"),
      SIGNATURE_DURATIONS.before +
        SIGNATURE_DURATIONS.passing +
        SIGNATURE_DURATIONS.after,
    );
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      window.clearTimeout(t3);
    };
  }, [enabled, runId]);

  return phase;
}

export function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState<boolean>(() => {
    if (typeof window === "undefined" || !window.matchMedia) return false;
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  });
  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mql = window.matchMedia("(prefers-reduced-motion: reduce)");
    const handler = (event: MediaQueryListEvent) => setReduced(event.matches);
    if (mql.addEventListener) {
      mql.addEventListener("change", handler);
      return () => mql.removeEventListener("change", handler);
    }
    mql.addListener(handler);
    return () => mql.removeListener(handler);
  }, []);
  return reduced;
}

export interface UseInViewOptions {
  threshold?: number;
}

export function useInView(
  ref: React.RefObject<Element | null>,
  options: UseInViewOptions = {},
): boolean {
  const { threshold = 0.3 } = options;
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (typeof IntersectionObserver === "undefined") {
      setInView(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            setInView(true);
            observer.disconnect();
            return;
          }
        }
      },
      { threshold },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [ref, threshold]);
  return inView;
}
