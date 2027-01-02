import "./StepTick.css";

export interface StepTickProps {
  currentStep: number;
}

const STEPS = [
  { n: 1, label: "Typed" },
  { n: 2, label: "Detected" },
  { n: 3, label: "Masked" },
  { n: 4, label: "Sent" },
  { n: 5, label: "Restored" },
] as const;

function stateFor(n: number, current: number): "default" | "current" | "past" {
  if (n === current) return "current";
  if (n < current) return "past";
  return "default";
}

export default function StepTick({ currentStep }: StepTickProps) {
  return (
    <nav
      className="steptick"
      data-testid="steptick"
      data-step-current={currentStep}
      aria-label="Scroll sequence steps"
    >
      <ol className="steptick-list">
        {STEPS.map(({ n, label }) => {
          const state = stateFor(n, currentStep);
          return (
            <li
              key={n}
              className="steptick-item"
              data-step-state={state}
              data-testid={`steptick-item-${n}`}
            >
              <a
                href={`#step-0${n}`}
                className="steptick-link"
              >
                <span className="steptick-number">0{n}</span>
                <span className="steptick-label">{label}</span>
              </a>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
