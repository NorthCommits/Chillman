import argparse
import contextlib
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable

from bench.cache import CachedDetector
from bench.dataset.generate import DATASET_PATH, load_dataset, test_split_sha256
from bench.dataset.freeze import FROZEN_PATH
from bench.detectors.base import BenchDetector, DetectorUnavailable
from bench.detectors.chilman import ChilmanBenchDetector
from bench.detectors.comprehend import ComprehendBenchDetector
from bench.detectors.guardrails import GuardrailsBenchDetector
from bench.models import (
    BenchmarkResults,
    DetectorResult,
    DetectorStatus,
    Sample,
    Split,
)
from bench.public_set import load_public_set
from bench.scoring import score


CACHE_DIR = Path(__file__).resolve().parent / ".cache"

DetectorPlan = list[tuple[str, Callable[[contextlib.ExitStack], BenchDetector], bool]]


def _not_run(name: str, reason: str) -> DetectorResult:
    return DetectorResult(
        name=name,
        status=DetectorStatus.NOT_RUN,
        reason=reason,
        by_type=[],
        by_language=[],
        recall=None,
        recall_any_type=None,
        precision=None,
        false_alarms=0,
        clean_messages_flagged=0,
        latency_ms_p50=None,
        latency_ms_p95=None,
        cost_per_1000_usd=None,
    )


def _presidio_detector(_stack: contextlib.ExitStack) -> BenchDetector:
    import presidio_analyzer  # noqa: F401
    from bench.detectors.presidio import PresidioBenchDetector

    return PresidioBenchDetector()


def _chilman_detector(_stack: contextlib.ExitStack) -> BenchDetector:
    return ChilmanBenchDetector()


def _comprehend_detector(_stack: contextlib.ExitStack) -> BenchDetector:
    return CachedDetector(ComprehendBenchDetector(), CACHE_DIR)


def _guardrails_builtin(stack: contextlib.ExitStack) -> BenchDetector:
    inner = stack.enter_context(GuardrailsBenchDetector(mode="builtin"))
    return CachedDetector(inner, CACHE_DIR)


def _guardrails_custom(stack: contextlib.ExitStack) -> BenchDetector:
    inner = stack.enter_context(GuardrailsBenchDetector(mode="custom"))
    return CachedDetector(inner, CACHE_DIR)


def default_plan() -> DetectorPlan:
    return [
        ("chilman_rules", _chilman_detector, True),
        ("presidio", _presidio_detector, False),
        ("comprehend", _comprehend_detector, False),
        ("guardrails", _guardrails_builtin, False),
        ("guardrails_custom", _guardrails_custom, False),
    ]


def _check_freeze(split: Split, dataset_path: Path, freeze_path: Path) -> tuple[int, str] | None:
    if split != Split.TEST:
        return None
    if not freeze_path.exists():
        return 2, "test split is not frozen; run bench.dataset.freeze after owner review"
    recorded = freeze_path.read_text(encoding="utf-8").strip()
    current = test_split_sha256(dataset_path)
    if recorded != current:
        return 3, "test split has changed; re-run owner review"
    return None


def _filter_split(samples: list[Sample], split: Split) -> list[Sample]:
    return [sample for sample in samples if sample.split == split]


def _score_entry(
    name: str,
    build: Callable[[contextlib.ExitStack], BenchDetector],
    critical: bool,
    stack: contextlib.ExitStack,
    samples: list[Sample],
) -> DetectorResult:
    try:
        detector = build(stack)
    except DetectorUnavailable as error:
        if critical:
            raise
        return _not_run(name, error.reason)
    except ImportError:
        if critical:
            raise
        return _not_run(name, "ImportError")
    return score(detector, samples)


def _public_output_path(output: Path, override: Path | None) -> Path:
    if override is not None:
        return override
    return output.with_name(output.stem + ".public.json")


def run(
    split: Split,
    output: Path,
    *,
    dataset_path: Path = DATASET_PATH,
    freeze_path: Path | None = None,
    plan: DetectorPlan | None = None,
    public_path: Path | None = None,
    public_output: Path | None = None,
) -> int:
    freeze_target = freeze_path if freeze_path is not None else FROZEN_PATH
    freeze = _check_freeze(split, dataset_path, freeze_target)
    if freeze is not None:
        code, message = freeze
        print(message, file=sys.stderr)
        return code

    samples = _filter_split(load_dataset(dataset_path), split)
    public_samples = load_public_set(public_path) if public_path is not None else None
    active_plan = plan if plan is not None else default_plan()

    with contextlib.ExitStack() as stack:
        detectors_results = [
            _score_entry(name, build, critical, stack, samples)
            for name, build, critical in active_plan
        ]
        public_results = None
        if public_samples is not None:
            public_results = [
                _score_entry(name, build, critical, stack, public_samples)
                for name, build, critical in active_plan
            ]

    results = BenchmarkResults(
        generated_at=datetime.now(UTC),
        split=split,
        sample_count=len(samples),
        dataset_sha256=test_split_sha256(dataset_path),
        detectors=detectors_results,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(results.model_dump_json(indent=2), encoding="utf-8")

    if public_results is not None:
        public_target = _public_output_path(output, public_output)
        public_payload = BenchmarkResults(
            generated_at=datetime.now(UTC),
            split=split,
            sample_count=len(public_samples or []),
            dataset_sha256=test_split_sha256(dataset_path),
            detectors=public_results,
        )
        public_target.parent.mkdir(parents=True, exist_ok=True)
        public_target.write_text(public_payload.model_dump_json(indent=2), encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["tune", "test"], required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--public", default=None)
    parser.add_argument("--public-output", default=None)
    args = parser.parse_args()
    return run(
        Split(args.split),
        Path(args.output),
        public_path=Path(args.public) if args.public else None,
        public_output=Path(args.public_output) if args.public_output else None,
    )


if __name__ == "__main__":
    sys.exit(main())
