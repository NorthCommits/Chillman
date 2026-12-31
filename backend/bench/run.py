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
from bench.scoring import score


CACHE_DIR = Path(__file__).resolve().parent / ".cache"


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


def _score_or_not_run(
    name: str, build: Callable[[], BenchDetector], samples: list[Sample]
) -> DetectorResult:
    try:
        detector = build()
    except DetectorUnavailable as error:
        return _not_run(name, error.reason)
    except ImportError:
        return _not_run(name, "ImportError")
    return score(detector, samples)


def _presidio_detector() -> BenchDetector:
    import presidio_analyzer  # noqa: F401
    from bench.detectors.presidio import PresidioBenchDetector

    return PresidioBenchDetector()


def _check_freeze(split: Split, dataset_path: Path) -> tuple[int, str] | None:
    if split != Split.TEST:
        return None
    if not FROZEN_PATH.exists():
        return 2, "test split is not frozen; run bench.dataset.freeze after owner review"
    recorded = FROZEN_PATH.read_text(encoding="utf-8").strip()
    current = test_split_sha256(dataset_path)
    if recorded != current:
        return 3, "test split has changed; re-run owner review"
    return None


def _filter_split(samples: list[Sample], split: Split) -> list[Sample]:
    return [sample for sample in samples if sample.split == split]


def run(split: Split, output: Path, dataset_path: Path = DATASET_PATH) -> int:
    freeze = _check_freeze(split, dataset_path)
    if freeze is not None:
        code, message = freeze
        print(message, file=sys.stderr)
        return code

    samples = _filter_split(load_dataset(dataset_path), split)
    detectors_results: list[DetectorResult] = []

    detectors_results.append(score(ChilmanBenchDetector(), samples))
    detectors_results.append(_score_or_not_run("presidio", _presidio_detector, samples))
    detectors_results.append(
        _score_or_not_run(
            "comprehend",
            lambda: CachedDetector(ComprehendBenchDetector(), CACHE_DIR),
            samples,
        )
    )

    with contextlib.ExitStack() as stack:
        def _builtin() -> BenchDetector:
            detector = stack.enter_context(GuardrailsBenchDetector(mode="builtin"))
            return CachedDetector(detector, CACHE_DIR)

        def _custom() -> BenchDetector:
            detector = stack.enter_context(GuardrailsBenchDetector(mode="custom"))
            return CachedDetector(detector, CACHE_DIR)

        detectors_results.append(_score_or_not_run("guardrails", _builtin, samples))
        detectors_results.append(_score_or_not_run("guardrails_custom", _custom, samples))

    results = BenchmarkResults(
        generated_at=datetime.now(UTC),
        split=split,
        sample_count=len(samples),
        dataset_sha256=test_split_sha256(dataset_path),
        detectors=detectors_results,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(results.model_dump_json(indent=2), encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["tune", "test"], required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    return run(Split(args.split), Path(args.output))


if __name__ == "__main__":
    sys.exit(main())
