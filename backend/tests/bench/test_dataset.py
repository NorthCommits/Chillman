import random
import re
from collections import Counter
from pathlib import Path

import pytest

from app.detect.checksums import is_valid_aadhaar
from app.detect.types import IdentifierType
from bench.dataset.generate import (
    fill,
    generate,
    generate_with_sources,
    load_dataset,
    test_split_sha256,
)
from bench.dataset.templates import CLEAN_TEMPLATES, PII_TEMPLATES
from bench.dataset.values import make_value
from bench.models import Language, Split


DATA_DIR = Path(__file__).resolve().parents[2] / "bench" / "data"
DATASET_PATH = DATA_DIR / "dataset.jsonl"
FROZEN_PATH = DATA_DIR / "test.sha256"


@pytest.fixture(scope="module")
def samples() -> list:
    return generate(seed=7)


def test_total_sample_count(samples: list) -> None:
    assert len(samples) == 300


def test_split_counts(samples: list) -> None:
    assert Counter(sample.split for sample in samples) == {
        Split.TUNE: 100,
        Split.TEST: 200,
    }


def test_clean_sample_floor(samples: list) -> None:
    clean = sum(1 for sample in samples if not sample.spans)
    assert clean >= 90


def test_all_languages_present(samples: list) -> None:
    assert {sample.language for sample in samples} == set(Language)


def test_all_identifier_types_appear_in_spans(samples: list) -> None:
    kinds = {
        detection.identifier_type
        for sample in samples
        for detection in sample.spans
    }
    assert kinds == set(IdentifierType)


def test_generation_is_deterministic(samples: list) -> None:
    assert generate(seed=7) == samples


def test_generation_differs_for_different_seed(samples: list) -> None:
    assert generate(seed=42) != samples


def test_aadhaar_spans_are_verhoeff_valid(samples: list) -> None:
    aadhaars = [
        sample.text[detection.start:detection.end]
        for sample in samples
        for detection in sample.spans
        if detection.identifier_type == IdentifierType.AADHAAR
    ]
    assert aadhaars
    assert all(is_valid_aadhaar(value) for value in aadhaars)


def test_spaced_aadhaar_sample_exists(samples: list) -> None:
    present = any(
        "spaced-digits" in sample.tags
        and any(d.identifier_type == IdentifierType.AADHAAR for d in sample.spans)
        for sample in samples
    )
    assert present


def test_devanagari_aadhaar_sample_exists(samples: list) -> None:
    present = any(
        "devanagari" in sample.tags
        and any(d.identifier_type == IdentifierType.AADHAAR for d in sample.spans)
        for sample in samples
    )
    assert present


def test_span_slice_is_never_empty(samples: list) -> None:
    for sample in samples:
        for detection in sample.spans:
            assert 0 <= detection.start < detection.end <= len(sample.text)
            assert sample.text[detection.start:detection.end]


def test_fill_produces_exact_span_slices() -> None:
    rng = random.Random(1)
    text, detections = fill("my PAN is {PAN} okay.", Language.EN, rng)
    assert len(detections) == 1
    assert detections[0].identifier_type == IdentifierType.PAN
    span = text[detections[0].start:detections[0].end]
    assert text == f"my PAN is {span} okay."


def test_fill_tracks_multiple_placeholders_with_devanagari() -> None:
    rng = random.Random(3)
    template = "आधार {AADHAAR:devanagari} और पैन {PAN}"
    text, detections = fill(template, Language.HI, rng)
    assert len(detections) == 2
    aadhaar_slice = text[detections[0].start:detections[0].end]
    pan_slice = text[detections[1].start:detections[1].end]
    assert is_valid_aadhaar(aadhaar_slice)
    assert text == f"आधार {aadhaar_slice} और पैन {pan_slice}"


def test_make_value_aadhaar_plain_is_12_digits() -> None:
    value = make_value(IdentifierType.AADHAAR, random.Random(0), "plain")
    assert len(value) == 12
    assert value.isdigit()
    assert is_valid_aadhaar(value)


def test_make_value_aadhaar_spaced_shape() -> None:
    value = make_value(IdentifierType.AADHAAR, random.Random(0), "spaced")
    parts = value.split(" ")
    assert len(parts) == 3 and all(len(part) == 4 for part in parts)
    assert is_valid_aadhaar(value)


def test_make_value_aadhaar_devanagari_passes_check() -> None:
    value = make_value(IdentifierType.AADHAAR, random.Random(0), "devanagari")
    assert all("\u0966" <= character <= "\u096F" for character in value)
    assert is_valid_aadhaar(value)


def test_dataset_file_matches_generated_samples(samples: list) -> None:
    if not DATASET_PATH.exists():
        pytest.skip("dataset.jsonl not generated yet; run python -m bench.dataset.generate")
    assert load_dataset(DATASET_PATH) == samples


def test_test_split_sha256_is_stable() -> None:
    if not DATASET_PATH.exists():
        pytest.skip("dataset.jsonl not generated yet")
    assert test_split_sha256(DATASET_PATH) == test_split_sha256(DATASET_PATH)


def test_frozen_sha_matches_dataset_when_present() -> None:
    assert (
        not FROZEN_PATH.exists()
        or FROZEN_PATH.read_text().strip() == test_split_sha256(DATASET_PATH)
    )


def test_no_unfilled_placeholder_braces(samples: list) -> None:
    for sample in samples:
        assert "{" not in sample.text
        assert "}" not in sample.text


def test_template_never_crosses_splits() -> None:
    pairs = generate_with_sources(seed=7)
    for sample, template in pairs:
        assert sample.split == template.split


def test_sentence_texts_disjoint_across_splits(samples: list) -> None:
    tune_texts = {sample.text for sample in samples if sample.split == Split.TUNE}
    test_texts = {sample.text for sample in samples if sample.split == Split.TEST}
    assert tune_texts.isdisjoint(test_texts)


def test_both_splits_cover_all_languages(samples: list) -> None:
    tune_languages = {s.language for s in samples if s.split == Split.TUNE}
    test_languages = {s.language for s in samples if s.split == Split.TEST}
    assert tune_languages == set(Language)
    assert test_languages == set(Language)


def test_both_splits_cover_all_identifier_types(samples: list) -> None:
    tune_types = {
        d.identifier_type
        for s in samples
        if s.split == Split.TUNE
        for d in s.spans
    }
    test_types = {
        d.identifier_type
        for s in samples
        if s.split == Split.TEST
        for d in s.spans
    }
    assert tune_types == set(IdentifierType)
    assert test_types == set(IdentifierType)


def test_all_sample_texts_are_unique(samples: list) -> None:
    assert len({sample.text for sample in samples}) == len(samples)


def test_clean_template_used_at_most_once() -> None:
    pairs = generate_with_sources(seed=7)
    counts = Counter(
        template.text for sample, template in pairs if not sample.spans
    )
    assert counts
    assert max(counts.values()) == 1


def test_pii_template_used_at_most_twice() -> None:
    pairs = generate_with_sources(seed=7)
    counts = Counter(
        template.text for sample, template in pairs if sample.spans
    )
    assert counts
    assert max(counts.values()) <= 2


def test_catalogue_minimums() -> None:
    assert len(CLEAN_TEMPLATES) >= 100
    assert len(PII_TEMPLATES) >= 100


_LOOKALIKE_DIGITS = re.compile(r"\b\d{10,16}\b")
_LOOKALIKE_NEAR_PAN = re.compile(r"\b[A-Z]{5}\d{5,}[A-Z]\b")
_LOOKALIKE_NEAR_IFSC = re.compile(r"\b[A-Z]{4}[1-9][A-Z0-9]{6}\b")

_DETECTOR_PAN = re.compile(r"\b[A-Za-z]{5}[0-9]{4}[A-Za-z]\b")
_DETECTOR_IFSC = re.compile(r"\b[A-Za-z]{4}0[A-Za-z0-9]{6}\b")


def has_lookalike(text: str) -> bool:
    if _LOOKALIKE_DIGITS.search(text):
        return True
    if _LOOKALIKE_NEAR_PAN.search(text):
        return True
    if _LOOKALIKE_NEAR_IFSC.search(text):
        return True
    if "@" in text:
        return True
    return False


def test_no_clean_sample_matches_pan_regex(samples: list) -> None:
    offenders = [s.id for s in samples if not s.spans and _DETECTOR_PAN.search(s.text)]
    assert offenders == [], f"clean samples match the PAN regex: {offenders}"


def test_no_clean_sample_matches_ifsc_regex(samples: list) -> None:
    offenders = [s.id for s in samples if not s.spans and _DETECTOR_IFSC.search(s.text)]
    assert offenders == [], f"clean samples match the IFSC regex: {offenders}"


def test_generated_pans_carry_p_as_fourth_letter(samples: list) -> None:
    from app.detect.types import IdentifierType

    offenders: list[tuple[str, str]] = []
    for sample in samples:
        for span in sample.spans:
            if span.identifier_type != IdentifierType.PAN:
                continue
            slice_text = sample.text[span.start : span.end]
            if " " in slice_text:
                parts = slice_text.split()
                if len(parts) != 10 or parts[3].lower() != "pee":
                    offenders.append((sample.id, slice_text))
            else:
                if len(slice_text) != 10 or slice_text[3].upper() != "P":
                    offenders.append((sample.id, slice_text))
    assert offenders == [], f"PAN spans missing P as fourth letter: {offenders}"


def test_clean_lookalike_floor_tune(samples: list) -> None:
    clean = [s for s in samples if s.split == Split.TUNE and not s.spans]
    assert clean
    caught = sum(1 for s in clean if has_lookalike(s.text))
    assert caught * 2 >= len(clean), f"{caught}/{len(clean)} tune clean carry look-alikes"


def test_clean_lookalike_floor_test(samples: list) -> None:
    clean = [s for s in samples if s.split == Split.TEST and not s.spans]
    assert clean
    caught = sum(1 for s in clean if has_lookalike(s.text))
    assert caught * 2 >= len(clean), f"{caught}/{len(clean)} test clean carry look-alikes"
