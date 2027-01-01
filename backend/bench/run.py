import argparse
import contextlib
import hashlib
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
        recall_supported_types=None,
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


BuiltDetector = tuple[str, BenchDetector | None, bool, str | None]


def _build_once(
    active_plan: DetectorPlan,
    stack: contextlib.ExitStack,
) -> list[BuiltDetector]:
    built: list[BuiltDetector] = []
    for name, build, critical in active_plan:
        try:
            detector = build(stack)
            built.append((name, detector, critical, None))
        except DetectorUnavailable as error:
            if critical:
                raise
            built.append((name, None, critical, error.reason))
        except ImportError:
            if critical:
                raise
            built.append((name, None, critical, "ImportError"))
    return built


def _score_built(built: list[BuiltDetector], samples: list[Sample]) -> list[DetectorResult]:
    return [
        _not_run(name, reason) if detector is None else score(detector, samples)
        for name, detector, _critical, reason in built
    ]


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
    public_samples: list[Sample] | None = None
    public_skipped = 0
    if public_path is not None:
        loaded = load_public_set(public_path)
        public_samples = loaded.samples
        public_skipped = loaded.skipped
        if public_skipped:
            print(
                f"public set: skipped {public_skipped} row(s) in languages the benchmark does not support",
                file=sys.stderr,
            )

    active_plan = plan if plan is not None else default_plan()

    with contextlib.ExitStack() as stack:
        built = _build_once(active_plan, stack)
        detectors_results = _score_built(built, samples)
        public_results = _score_built(built, public_samples) if public_samples is not None else None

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
            dataset_sha256=hashlib.sha256(public_path.read_bytes()).hexdigest(),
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
