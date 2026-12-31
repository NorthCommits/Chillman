from pathlib import Path

from app.detect.types import IdentifierType
from bench.models import Language, Split
from bench.public_set import load_public_set


FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_PATH = FIXTURES / "public_set_sample.jsonl"
MANIFEST_PATH = FIXTURES / "public_set_manifest.json"


def test_load_public_set_maps_entities_and_languages() -> None:
    result = load_public_set(SAMPLE_PATH, manifest_path=MANIFEST_PATH)
    samples = result.samples
    assert [s.id for s in samples] == ["p-001", "p-002", "p-003", "p-004"]
    assert [s.split for s in samples] == [Split.TEST] * 4
    assert samples[0].spans[0].identifier_type == IdentifierType.PAN
    assert samples[1].spans[0].identifier_type == IdentifierType.PHONE
    assert samples[2].spans[0].identifier_type == IdentifierType.UPI
    assert samples[1].language == Language.EN
    assert samples[2].language == Language.HINGLISH
    assert samples[3].spans == []


def test_load_public_set_skips_unsupported_language_listed_in_manifest() -> None:
    result = load_public_set(SAMPLE_PATH, manifest_path=MANIFEST_PATH)
    assert result.skipped == 1
    assert all(s.language != Language.EN or "ta" not in s.text for s in result.samples)


def test_load_public_set_counts_rows_dropped_without_manifest(tmp_path: Path) -> None:
    data = tmp_path / "mixed.jsonl"
    data.write_text(
        '{"text": "x", "language": "en", "entities": []}\n'
        '{"text": "y", "language": "ta", "entities": []}\n'
        '{"text": "z", "language": "fr", "entities": []}\n',
        encoding="utf-8",
    )
    result = load_public_set(data)
    assert [s.id for s in result.samples] == ["p-001"]
    assert result.skipped == 2


def test_manifest_accepts_language_counts_object() -> None:
    result = load_public_set(SAMPLE_PATH, manifest_path=MANIFEST_PATH)
    assert len(result.samples) == 4
    assert result.skipped == 1
