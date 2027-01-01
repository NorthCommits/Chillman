import json
from pathlib import Path

import pytest

from app.detect.types import Detection, IdentifierType
from bench.cache import CachedDetector
from bench.detectors.base import DetectorUnavailable
from bench.models import BenchmarkResults, Language, Sample, Split
from bench.run import default_plan, run


BACKEND_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = BACKEND_ROOT / "bench" / "data" / "dataset.jsonl"
FIXTURES = Path(__file__).parent / "fixtures"


class _CountingDetector:
    name = "counting"
    supported_types = frozenset({IdentifierType.PAN})
    cost_per_1000_usd = 0.0

    def __init__(self) -> None:
        self.calls = 0

    def detect(self, text: str) -> list[Detection]:
        self.calls += 1
        return []


class _UnavailableDetector:
    name = "u"
    supported_types = frozenset()
    cost_per_1000_usd = 0.0

    def detect(self, text: str) -> list[Detection]:
        raise DetectorUnavailable("blocked")


class _FakeChilman:
    name = "chilman_rules"
    supported_types = frozenset(IdentifierType)
    cost_per_1000_usd = 0.0

    def detect(self, text: str) -> list[Detection]:
        return []


def _fake_plan():
    return [("chilman_rules", lambda stack: _FakeChilman(), True)]


def test_default_plan_lists_every_detector() -> None:
    names = [name for name, _build, _crit in default_plan()]
    assert names == [
        "chilman_rules",
        "presidio",
        "comprehend",
        "guardrails",
        "guardrails_custom",
    ]


def test_run_test_split_missing_freeze_exits_two(tmp_path: Path, capsys) -> None:
    freeze = tmp_path / "test.sha256"
    out = tmp_path / "results.json"
    code = run(
        Split.TEST,
        out,
        freeze_path=freeze,
        plan=_fake_plan(),
    )
    captured = capsys.readouterr()
    assert code == 2
    assert "not frozen" in captured.err
    assert not out.exists()


def test_run_test_split_mismatched_freeze_exits_three(tmp_path: Path, capsys) -> None:
    freeze = tmp_path / "test.sha256"
    freeze.write_text("0" * 64 + "\n", encoding="utf-8")
    out = tmp_path / "results.json"
    code = run(
        Split.TEST,
        out,
        freeze_path=freeze,
        plan=_fake_plan(),
    )
    captured = capsys.readouterr()
    assert code == 3
    assert "changed" in captured.err
    assert not out.exists()


def test_run_tune_split_writes_benchmark_results(tmp_path: Path) -> None:
    out = tmp_path / "results.json"
    code = run(
        Split.TUNE,
        out,
        freeze_path=tmp_path / "test.sha256",
        plan=_fake_plan(),
    )
    assert code == 0
    assert out.exists()
    parsed = BenchmarkResults.model_validate_json(out.read_text(encoding="utf-8"))
    assert parsed.split == Split.TUNE
    assert [d.name for d in parsed.detectors] == ["chilman_rules"]


def test_run_tune_split_leaves_real_freeze_file_untouched(tmp_path: Path) -> None:
    real_freeze = DATASET_PATH.parent / "test.sha256"
    existed_before = real_freeze.exists()
    run(
        Split.TUNE,
        tmp_path / "results.json",
        freeze_path=tmp_path / "test.sha256",
        plan=_fake_plan(),
    )
    assert real_freeze.exists() == existed_before


def test_run_writes_public_results_file(tmp_path: Path) -> None:
    out = tmp_path / "results.json"
    code = run(
        Split.TUNE,
        out,
        freeze_path=tmp_path / "test.sha256",
        plan=_fake_plan(),
        public_path=FIXTURES / "public_set_sample.jsonl",
    )
    assert code == 0
    public_out = out.with_name("results.public.json")
    assert public_out.exists()
    parsed = BenchmarkResults.model_validate_json(public_out.read_text(encoding="utf-8"))
    assert parsed.sample_count == 4


def test_run_public_results_record_public_file_hash(tmp_path: Path) -> None:
    import hashlib

    public_path = FIXTURES / "public_set_sample.jsonl"
    out = tmp_path / "results.json"
    code = run(
        Split.TUNE,
        out,
        freeze_path=tmp_path / "test.sha256",
        plan=_fake_plan(),
        public_path=public_path,
    )
    assert code == 0
    main_parsed = BenchmarkResults.model_validate_json(out.read_text(encoding="utf-8"))
    public_parsed = BenchmarkResults.model_validate_json(
        out.with_name("results.public.json").read_text(encoding="utf-8"),
    )
    expected = hashlib.sha256(public_path.read_bytes()).hexdigest()
    assert public_parsed.dataset_sha256 == expected
    assert public_parsed.dataset_sha256 != main_parsed.dataset_sha256


def test_run_reuses_detector_across_main_and_public_sets(tmp_path: Path, capsys) -> None:
    builds: dict[str, int] = {}

    def _build(stack) -> _FakeChilman:
        builds["chilman"] = builds.get("chilman", 0) + 1
        return _FakeChilman()

    code = run(
        Split.TUNE,
        tmp_path / "results.json",
        freeze_path=tmp_path / "test.sha256",
        plan=[("chilman_rules", _build, True)],
        public_path=FIXTURES / "public_set_sample.jsonl",
    )
    assert code == 0
    assert builds["chilman"] == 1
    captured = capsys.readouterr()
    assert "skipped 1 row(s)" in captured.err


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


def test_cached_detector_persists_latency(tmp_path: Path) -> None:
    inner = _CountingDetector()
    cache_dir = tmp_path / ".cache"
    wrapped = CachedDetector(inner, cache_dir)
    wrapped.detect("hi")
    stored = wrapped.last_latency_ms
    assert stored > 0.0

    inner_again = _CountingDetector()
    wrapped_again = CachedDetector(inner_again, cache_dir)
    wrapped_again.detect("hi")
    assert wrapped_again.last_latency_ms == pytest.approx(stored, rel=1e-6)

    line = (cache_dir / "counting.jsonl").read_text(encoding="utf-8").strip().splitlines()[0]
    record = json.loads(line)
    assert record["latency_ms"] == pytest.approx(stored, rel=1e-6)


class _FingerprintDetector:
    name = "fp"
    supported_types = frozenset()
    cost_per_1000_usd = 0.0

    def __init__(self, token: str) -> None:
        self._token = token

    def cache_fingerprint(self) -> str:
        return self._token

    def detect(self, text: str) -> list[Detection]:
        return []


def test_cached_detector_scopes_cache_by_fingerprint(tmp_path: Path) -> None:
    cache_dir = tmp_path / ".cache"
    CachedDetector(_FingerprintDetector("aaa"), cache_dir).detect("hi")
    CachedDetector(_FingerprintDetector("bbb"), cache_dir).detect("hi")
    files = sorted(p.name for p in cache_dir.glob("fp-*.jsonl"))
    assert files == ["fp-aaa.jsonl", "fp-bbb.jsonl"]


def test_cached_detector_does_not_cache_failures(tmp_path: Path) -> None:
    cache_dir = tmp_path / ".cache"
    wrapped = CachedDetector(_UnavailableDetector(), cache_dir)
    with pytest.raises(DetectorUnavailable):
        wrapped.detect("hi")
    cache_file = cache_dir / "u.jsonl"
    assert not cache_file.exists()
