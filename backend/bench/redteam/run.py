import argparse
import sys
from pathlib import Path

from app.core.settings import get_settings
from app.detect.rules import RuleDetector
from bench.redteam.agent import build_agent
from bench.redteam.harness import run_redteam


DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / ".cache" / "redteam.jsonl"
DEFAULT_SEED = 7


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bench.redteam.run")
    parser.add_argument("--budget", type=int, required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args(argv)

    settings = get_settings()
    agent = build_agent(settings)
    result = run_redteam(
        agent=agent,
        detector=RuleDetector(),
        budget=args.budget,
        output_path=args.output,
        seed=args.seed,
    )
    print(
        f"redteam: written={result.written} "
        f"caught={result.caught} skipped={result.skipped}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
