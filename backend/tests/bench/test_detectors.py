import pytest

from app.detect.types import IdentifierType
from bench.detectors.chilman import ChilmanBenchDetector


def test_chilman_detects_pan() -> None:
    detector = ChilmanBenchDetector()
    text = "My PAN is ABCPE1234F"
    detections = detector.detect(text)
    pan_detections = [d for d in detections if d.identifier_type == IdentifierType.PAN]
    assert pan_detections
    assert text[pan_detections[0].start:pan_detections[0].end] == "ABCPE1234F"


def test_chilman_supported_types_is_full_set() -> None:
    assert ChilmanBenchDetector().supported_types == frozenset(IdentifierType)


def test_chilman_cost_is_zero() -> None:
    assert ChilmanBenchDetector().cost_per_1000_usd == 0.0


def _presidio_detector():
    pytest.importorskip("presidio_analyzer")
    from bench.detectors.presidio import PresidioBenchDetector

    try:
        return PresidioBenchDetector()
    except OSError as error:
        pytest.skip(f"presidio spaCy model unavailable: {error}")


def test_presidio_finds_pan() -> None:
    detector = _presidio_detector()
    detections = detector.detect("My PAN is ABCPE1234F for records.")
    assert any(d.identifier_type == IdentifierType.PAN for d in detections)


def test_presidio_supported_types_excludes_what_it_cannot_detect() -> None:
    detector = _presidio_detector()
    assert IdentifierType.UPI not in detector.supported_types
    assert IdentifierType.BANK_ACCOUNT not in detector.supported_types
    assert IdentifierType.IFSC not in detector.supported_types
    assert IdentifierType.PAN in detector.supported_types
    assert IdentifierType.AADHAAR in detector.supported_types
