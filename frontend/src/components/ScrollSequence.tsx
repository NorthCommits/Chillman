import { useEffect, useLayoutEffect, useRef, useState } from "react";
import StepTick from "./StepTick";
import LiveLine from "./LiveLine";
import { EXAMPLE_SPANS } from "./DarkBand";
import { currentVariantFor } from "./LiveLine";
import {
  useInView,
  usePrefersReducedMotion,
  useSignaturePhases,
} from "../lib/useSignaturePhases";
import "./ScrollSequence.css";

const EXAMPLE_RAW = "My PAN is ABCPE1234F and my phone is 9876543210.";
const EXAMPLE_MASKED = "My PAN is <PAN_1> and my phone is <PHONE_1>.";

export default function ScrollSequence() {
  const reducedMotion = usePrefersReducedMotion();
  const [currentStep, setCurrentStep] = useState(1);
  const sectionRefs = useRef<Array<HTMLElement | null>>([]);
  const rootRef = useRef<HTMLDivElement>(null);
  const liveRef = useRef<HTMLParagraphElement>(null);

  useLayoutEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const tickNav = root.querySelector(
      "[data-testid='steptick']",
    ) as HTMLElement | null;
    if (!tickNav) return;
    const apply = () => {
      const height = tickNav.getBoundingClientRect().height;
      root.style.setProperty("--steptick-height", `${Math.ceil(height)}px`);
    };
    apply();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(apply);
    observer.observe(tickNav);
    window.addEventListener("resize", apply);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", apply);
    };
  }, []);
  const liveInView = useInView(liveRef, { threshold: 1 });
  const cyclePhase = useSignaturePhases({
    enabled: liveInView && !reducedMotion,
  });
  const livePhase = reducedMotion ? "hold" : cyclePhase;
  const liveVariant = currentVariantFor(livePhase);

  useEffect(() => {
    if (reducedMotion) return;
    if (typeof IntersectionObserver === "undefined") return;
    const observers: IntersectionObserver[] = [];
    sectionRefs.current.forEach((el, index) => {
      if (!el) return;
      const observer = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            if (entry.isIntersecting) setCurrentStep(index + 1);
          }
        },
        { rootMargin: "-45% 0px -45% 0px", threshold: 0 },
      );
      observer.observe(el);
      observers.push(observer);
    });
    return () => observers.forEach((o) => o.disconnect());
  }, [reducedMotion]);

  const setRef = (index: number) => (el: HTMLElement | null) => {
    sectionRefs.current[index] = el;
  };

  return (
    <div
      className="scroll-sequence"
      data-testid="scroll-sequence"
      ref={rootRef}
    >
      <StepTick currentStep={currentStep} />
      <div className="scroll-sequence-steps">
        <section
          id="step-01"
          ref={setRef(0)}
          className="step-section"
          data-testid="step-section-1"
          aria-labelledby="step-01-heading"
        >
          <h3 id="step-01-heading" className="step-heading">
            <span className="step-heading-number">01</span> Typed
          </h3>
          <p className="step-copy">
            You type into the Chilman field. Our server receives the raw text
            exactly as typed, character for character.
          </p>
          <pre className="step-sample">{EXAMPLE_RAW}</pre>
          <p className="step-note">Made-up example.</p>
        </section>

        <section
          id="step-02"
          ref={setRef(1)}
          className="step-section"
          data-testid="step-section-2"
          aria-labelledby="step-02-heading"
        >
          <h3 id="step-02-heading" className="step-heading">
            <span className="step-heading-number">02</span> Detected
          </h3>
          <p className="step-copy">
            Our detectors scan the raw text for Indian identifiers in English,
            Hindi and Hinglish. What they find is marked inside the sentence;
            anything they miss stays in the sentence as typed.
          </p>
          <p className="step-sample">
            My PAN is{" "}
            <mark className="step-sample-mark">ABCPE1234F</mark> and my phone
            is <mark className="step-sample-mark">9876543210</mark>.
          </p>
          <p className="step-note">Made-up example.</p>
        </section>

        <section
          id="step-03"
          ref={setRef(2)}
          className="step-section"
          data-testid="step-section-3"
          aria-labelledby="step-03-heading"
        >
          <h3 id="step-03-heading" className="step-heading">
            <span className="step-heading-number">03</span> Masked
          </h3>
          <p className="step-copy">
            The server swaps each detected identifier for a token. In this
            demo the mapping lasts only for your request. In the proxy itself,
            it is stored encrypted so replies can be restored and your records
            audited.
          </p>
          <p
            ref={liveRef}
            className={`darkband-live darkband-live--${liveVariant}`}
            data-phase={livePhase}
            data-testid="step-3-live"
          >
            <LiveLine spans={EXAMPLE_SPANS} />
          </p>
          <p className="step-note">Made-up example.</p>
        </section>

        <section
          id="step-04"
          ref={setRef(3)}
          className="step-section"
          data-testid="step-section-4"
          aria-labelledby="step-04-heading"
        >
          <h3 id="step-04-heading" className="step-heading">
            <span className="step-heading-number">04</span> Sent
          </h3>
          <p className="step-copy">
            Only the masked text reaches the model, which runs in the United
            States. Any identifier our detectors miss is sent as typed — the
            model sees it unchanged. Names and addresses are not masked either.
          </p>
          <pre className="step-sample">{EXAMPLE_MASKED}</pre>
          <p className="step-note">Made-up example.</p>
        </section>

        <section
          id="step-05"
          ref={setRef(4)}
          className="step-section"
          data-testid="step-section-5"
          aria-labelledby="step-05-heading"
        >
          <h3 id="step-05-heading" className="step-heading">
            <span className="step-heading-number">05</span> Restored
          </h3>
          <p className="step-copy">
            The model's reply comes back. Our server restores the real values
            from the token mapping before anything leaves the server for the
            browser.
          </p>
          <pre className="step-sample">{EXAMPLE_RAW}</pre>
          <p className="step-note">Made-up example.</p>
        </section>
      </div>
    </div>
  );
}
