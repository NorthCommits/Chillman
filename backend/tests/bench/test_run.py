import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.detect.types import Detection, IdentifierType
from bench.cache import CachedDetector
from bench.detectors.base import DetectorUnavailable
from bench.models import BenchmarkResults, Split


BACKEND_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = BACKEND_ROOT / "bench" / "data" / "dataset.jsonl"


def _run_bench(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "bench.run", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


def test_run_test_split_missing_freeze_exits_two(tmp_path: Path, monkeypatch) -> None:
    sha_path = DATASET_PATH.parent / "test.sha256"
    assert not sha_path.exists(), "test.sha256 must not be committed before freeze"
    out = tmp_path / "results.json"
    result = _run_bench(
        ["--split", "test", "--output", str(out)],
        cwd=BACKEND_ROOT,
    )
    assert result.returncode == 2, result.stderr
    assert "not frozen" in result.stderr
    assert not out.exists()


def test_run_test_split_mismatched_freeze_exits_three(tmp_path: Path) -> None:
    sha_path = DATASET_PATH.parent / "test.sha256"
    assert not sha_path.exists()
    sha_path.write_text("0" * 64 + "\n", encoding="utf-8")
    try:
        out = tmp_path / "results.json"
        result = _run_bench(
            ["--split", "test", "--output", str(out)],
            cwd=BACKEND_ROOT,
        )
        assert result.returncode == 3, result.stderr
        assert "changed" in result.stderr
        assert not out.exists()
    finally:
        sha_path.unlink()


def test_run_tune_split_writes_benchmark_results(tmp_path: Path) -> None:
    out = tmp_path / "results.json"
    result = _run_bench(
        ["--split", "tune", "--output", str(out)],
        cwd=BACKEND_ROOT,
    )
    assert result.returncode == 0, result.stderr
    assert out.exists()
    parsed = BenchmarkResults.model_validate_json(out.read_text(encoding="utf-8"))
    assert parsed.split == Split.TUNE
    names = {d.name for d in parsed.detectors}
    assert "chilman_rules" in names


class _CountingDetector:
    name = "counting"
    supported_types = frozenset({IdentifierType.PAN})
    cost_per_1000_usd = 0.0

    def __init__(self) -> None:
        self.calls = 0

    def detect(self, text: str) -> list[Detection]:
        self.calls += 1
        return []


def test_cached_detector_hits_cache_on_second_run(tmp_path: Path) -> None:
    inner = _CountingDetector()
    cache_dir = tmp_path / ".cache"
    wrapped = CachedDetector(inner, cache_dir)
    wrapped.detect("hello")
    wrapped.detect("hello")
    wrapped.detect("world")
    assert inner.calls == 2

    inner_again = _CountingDetector()
    wrapped_again = CachedDetector(inner_again, cache_dir)
    wrapped_again.detect("hello")
    wrapped_again.detect("world")
    assert inner_again.calls == 0
    cache_file = cache_dir / "counting.jsonl"
    assert cache_file.exists()


class _UnavailableDetector:
    name = "u"
    supported_types = frozenset()
    cost_per_1000_usd = 0.0

    def detect(self, text: str) -> list[Detection]:
        raise DetectorUnavailable("blocked")


def test_cached_detector_does_not_cache_failures(tmp_path: Path) -> None:
    cache_dir = tmp_path / ".cache"
    wrapped = CachedDetector(_UnavailableDetector(), cache_dir)
    with pytest.raises(DetectorUnavailable):
        wrapped.detect("hi")
    cache_file = cache_dir / "u.jsonl"
    assert not cache_file.exists()
