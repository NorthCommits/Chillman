import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.api.playground_schemas import PlaygroundRequest
from bench.models import BenchmarkResults, DetectorStatus, Language, Sample, Split


FIXTURE_PATH = (
    Path(__file__).resolve().parents[2]
    / "bench"
    / "fixtures"
    / "results.example.json"
)


def test_sample_rejects_unknown_field() -> None:
    with pytest.raises(ValidationError):
        Sample.model_validate(
            {
                "id": "t-001",
                "split": Split.TEST.value,
                "language": Language.EN.value,
                "text": "hello",
                "spans": [],
                "tags": [],
                "surprise": "nope",
            }
        )


def test_playground_request_rejects_empty_text() -> None:
    with pytest.raises(ValidationError):
        PlaygroundRequest(text="")


def test_playground_request_rejects_too_long_text() -> None:
    with pytest.raises(ValidationError):
        PlaygroundRequest(text="a" * 1001)


def test_playground_request_accepts_boundaries() -> None:
    assert PlaygroundRequest(text="a").text == "a"
    one_thousand = "a" * 1000
    assert PlaygroundRequest(text=one_thousand).text == one_thousand


def test_playground_request_defaults_use_model_to_false() -> None:
    assert PlaygroundRequest(text="hi").use_model is False


def test_playground_request_rejects_unknown_field() -> None:
    with pytest.raises(ValidationError):
        PlaygroundRequest.model_validate({"text": "hi", "mystery": True})


def test_results_example_validates_as_benchmark_results() -> None:
    payload = json.loads(FIXTURE_PATH.read_text())
    BenchmarkResults.model_validate(payload)


def test_results_example_has_one_ran_and_one_not_run() -> None:
    results = BenchmarkResults.model_validate_json(FIXTURE_PATH.read_text())
    statuses = [detector.status for detector in results.detectors]
    assert DetectorStatus.RAN in statuses
    assert DetectorStatus.NOT_RUN in statuses


def test_not_run_detector_in_fixture_has_a_reason() -> None:
    results = BenchmarkResults.model_validate_json(FIXTURE_PATH.read_text())
    not_run = [d for d in results.detectors if d.status == DetectorStatus.NOT_RUN]
    assert not_run
    for detector in not_run:
        assert detector.reason
