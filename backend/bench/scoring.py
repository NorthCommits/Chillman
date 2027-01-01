import time
from statistics import quantiles

from app.detect.types import Detection, IdentifierType
from bench.detectors.base import BenchDetector, DetectorUnavailable
from bench.models import (
    DetectorResult,
    DetectorStatus,
    Language,
    LanguageScore,
    Sample,
    TypeScore,
)


def is_caught(gold: Detection, found: list[Detection], match_type: bool) -> bool:
    covered = [False] * (gold.end - gold.start)
    for detection in found:
        if match_type and detection.identifier_type != gold.identifier_type:
            continue
        overlap_start = max(detection.start, gold.start)
        overlap_end = min(detection.end, gold.end)
        for position in range(overlap_start, overlap_end):
            covered[position - gold.start] = True
    return all(covered)


def _overlaps_any(detection: Detection, gold_spans: list[Detection]) -> bool:
    for gold in gold_spans:
        if detection.start < gold.end and gold.start < detection.end:
            return True
    return False


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    cuts = quantiles(values, n=100, method="inclusive")
    return cuts[int(percentile) - 1]


def score(detector: BenchDetector, samples: list[Sample]) -> DetectorResult:
    gold_by_type: dict[IdentifierType, int] = {kind: 0 for kind in IdentifierType}
    caught_by_type: dict[IdentifierType, int] = {kind: 0 for kind in IdentifierType}
    gold_by_language: dict[Language, int] = {language: 0 for language in Language}
    caught_by_language: dict[Language, int] = {language: 0 for language in Language}
    total_gold = 0
    total_caught = 0
    total_caught_any_type = 0
    supported_gold = 0
    supported_caught = 0
    true_positives = 0
    false_alarms = 0
    clean_messages_flagged = 0
    latencies_ms: list[float] = []

    for sample in samples:
        start = time.perf_counter()
        try:
            found = detector.detect(sample.text)
        except DetectorUnavailable as error:
            return DetectorResult(
                name=detector.name,
                status=DetectorStatus.NOT_RUN,
                reason=error.reason,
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
        measured_ms = (time.perf_counter() - start) * 1000.0
        reported_ms = getattr(detector, "last_latency_ms", None)
        latencies_ms.append(reported_ms if reported_ms else measured_ms)

        for gold in sample.spans:
            total_gold += 1
            gold_by_type[gold.identifier_type] += 1
            gold_by_language[sample.language] += 1
            supported = gold.identifier_type in detector.supported_types
            if supported:
                supported_gold += 1
            caught_typed = supported and is_caught(gold, found, match_type=True)
            if caught_typed:
                caught_by_type[gold.identifier_type] += 1
                caught_by_language[sample.language] += 1
                total_caught += 1
                supported_caught += 1
            if is_caught(gold, found, match_type=False):
                total_caught_any_type += 1

        for detection in found:
            if _overlaps_any(detection, sample.spans):
                true_positives += 1
            else:
                false_alarms += 1
        if not sample.spans and found:
            clean_messages_flagged += 1

    by_type = [
        TypeScore(
            identifier_type=kind,
            gold=gold_by_type[kind],
            caught=caught_by_type[kind],
            supported=kind in detector.supported_types,
            recall=(caught_by_type[kind] / gold_by_type[kind]) if gold_by_type[kind] else None,
        )
        for kind in IdentifierType
    ]
    by_language = [
        LanguageScore(
            language=language,
            gold=gold_by_language[language],
            caught=caught_by_language[language],
            recall=(
                caught_by_language[language] / gold_by_language[language]
                if gold_by_language[language]
                else None
            ),
        )
        for language in Language
    ]
    recall = (total_caught / total_gold) if total_gold else None
    recall_any_type = (total_caught_any_type / total_gold) if total_gold else None
    recall_supported_types = (
        (supported_caught / supported_gold) if supported_gold else None
    )
    total_detections = true_positives + false_alarms
    precision = (true_positives / total_detections) if total_detections else None

    return DetectorResult(
        name=detector.name,
        status=DetectorStatus.RAN,
        reason=None,
        by_type=by_type,
        by_language=by_language,
        recall=recall,
        recall_any_type=recall_any_type,
        recall_supported_types=recall_supported_types,
        precision=precision,
        false_alarms=false_alarms,
        clean_messages_flagged=clean_messages_flagged,
        latency_ms_p50=_percentile(latencies_ms, 50),
        latency_ms_p95=_percentile(latencies_ms, 95),
        cost_per_1000_usd=detector.cost_per_1000_usd,
    )
