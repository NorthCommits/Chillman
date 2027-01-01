from app.detect.types import Detection, IdentifierType
from bench.detectors.base import DetectorUnavailable
from bench.models import DetectorStatus, Language, Sample, Split
from bench.scoring import is_caught, score


def _sample(text: str, spans: list[Detection], language: Language = Language.EN, split: Split = Split.TEST, identifier: str = "s-1") -> Sample:
    return Sample(id=identifier, split=split, language=language, text=text, spans=spans, tags=[])


class _FixedDetector:
    def __init__(self, response: list[Detection], supported: frozenset[IdentifierType] | None = None) -> None:
        self.name = "fixed"
        self.supported_types = supported or frozenset(IdentifierType)
        self.cost_per_1000_usd = 0.0
        self._response = response

    def detect(self, text: str) -> list[Detection]:
        del text
        return list(self._response)


class _UnavailableDetector:
    name = "aws"
    supported_types: frozenset[IdentifierType] = frozenset(IdentifierType)
    cost_per_1000_usd = 0.0

    def detect(self, text: str) -> list[Detection]:
        del text
        raise DetectorUnavailable("not subscribed")


def test_partial_coverage_misses() -> None:
    gold = Detection(identifier_type=IdentifierType.AADHAAR, start=0, end=12)
    found = [Detection(identifier_type=IdentifierType.AADHAAR, start=0, end=8)]
    assert is_caught(gold, found, match_type=False) is False


def test_stitched_coverage_hits() -> None:
    gold = Detection(identifier_type=IdentifierType.AADHAAR, start=0, end=12)
    found = [
        Detection(identifier_type=IdentifierType.AADHAAR, start=0, end=8),
        Detection(identifier_type=IdentifierType.AADHAAR, start=8, end=12),
    ]
    assert is_caught(gold, found, match_type=False) is True


def test_type_mismatch_misses() -> None:
    gold = Detection(identifier_type=IdentifierType.PAN, start=0, end=10)
    found = [Detection(identifier_type=IdentifierType.PHONE, start=0, end=10)]
    assert is_caught(gold, found, match_type=True) is False
    assert is_caught(gold, found, match_type=False) is True


def test_false_alarm_on_clean_sample() -> None:
    samples = [_sample("hello world", [])]
    detector = _FixedDetector(
        [Detection(identifier_type=IdentifierType.PHONE, start=0, end=5)]
    )
    result = score(detector, samples)
    assert result.false_alarms == 1
    assert result.clean_messages_flagged == 1
    assert result.precision == 0.0


def test_unsupported_type_scored_as_miss() -> None:
    gold = Detection(identifier_type=IdentifierType.UPI, start=5, end=15)
    samples = [_sample("send to someone@okaxis", [gold])]
    detector = _FixedDetector([], supported=frozenset({IdentifierType.PAN}))
    result = score(detector, samples)
    upi_score = next(s for s in result.by_type if s.identifier_type == IdentifierType.UPI)
    assert upi_score.supported is False
    assert upi_score.gold == 1
    assert upi_score.caught == 0
    assert upi_score.recall == 0.0


def test_recall_none_when_no_gold_spans() -> None:
    samples = [_sample("nothing to see", [])]
    detector = _FixedDetector([])
    result = score(detector, samples)
    assert result.recall is None
    assert result.recall_any_type is None


def test_precision_none_when_no_detections() -> None:
    samples = [_sample("plain message", [])]
    detector = _FixedDetector([])
    result = score(detector, samples)
    assert result.precision is None


def test_detector_unavailable_translates_to_not_run() -> None:
    samples = [_sample("anything", [])]
    result = score(_UnavailableDetector(), samples)
    assert result.status == DetectorStatus.NOT_RUN
    assert result.reason == "not subscribed"
    assert result.by_type == []
    assert result.by_language == []
    assert result.recall is None
    assert result.recall_any_type is None
    assert result.recall_supported_types is None
    assert result.precision is None
    assert result.false_alarms == 0
    assert result.clean_messages_flagged == 0
    assert result.latency_ms_p50 is None
    assert result.latency_ms_p95 is None
    assert result.cost_per_1000_usd is None


def test_recall_supported_types_equals_recall_when_all_types_supported() -> None:
    gold = Detection(identifier_type=IdentifierType.PAN, start=0, end=10)
    samples = [_sample("ABCDE1234F ok", [gold])]
    detector = _FixedDetector(
        [Detection(identifier_type=IdentifierType.PAN, start=0, end=10)]
    )
    result = score(detector, samples)
    assert result.recall == 1.0
    assert result.recall_supported_types == 1.0


def test_recall_supported_types_ignores_unsupported_gold() -> None:
    pan_gold = Detection(identifier_type=IdentifierType.PAN, start=4, end=14)
    upi_gold = Detection(identifier_type=IdentifierType.UPI, start=0, end=3)
    samples = [
        _sample("PAN ABCDE1234F end", [pan_gold], identifier="s-1"),
        _sample("upi someone@okaxis", [upi_gold], identifier="s-2"),
    ]
    detector = _FixedDetector(
        [Detection(identifier_type=IdentifierType.PAN, start=4, end=14)],
        supported=frozenset({IdentifierType.PAN}),
    )
    result = score(detector, samples)
    assert result.recall == 0.5
    assert result.recall_supported_types == 1.0


def test_recall_supported_types_none_when_no_supported_gold() -> None:
    upi_gold = Detection(identifier_type=IdentifierType.UPI, start=0, end=3)
    samples = [_sample("upi someone@okaxis", [upi_gold])]
    detector = _FixedDetector([], supported=frozenset({IdentifierType.PAN}))
    result = score(detector, samples)
    assert result.recall_supported_types is None


def test_score_computes_by_language_and_recall() -> None:
    hi_gold = Detection(identifier_type=IdentifierType.PAN, start=10, end=20)
    en_gold = Detection(identifier_type=IdentifierType.PAN, start=0, end=10)
    samples = [
        _sample("ABCDE1234F end", [en_gold], language=Language.EN, identifier="s-1"),
        _sample("नमस्ते ABCDE1234F end", [hi_gold], language=Language.HI, identifier="s-2"),
    ]
    detector = _FixedDetector(
        [Detection(identifier_type=IdentifierType.PAN, start=0, end=10)]
    )
    result = score(detector, samples)
    en_lang = next(s for s in result.by_language if s.language == Language.EN)
    hi_lang = next(s for s in result.by_language if s.language == Language.HI)
    assert en_lang.caught == 1 and en_lang.gold == 1
    assert hi_lang.caught == 0 and hi_lang.gold == 1
    assert result.recall == 0.5
