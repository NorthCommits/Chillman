from pathlib import Path

import pytest

from app.detect.types import IdentifierType
from bench.models import Language, Split
from bench.public_set import load_public_set


FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_PATH = FIXTURES / "public_set_sample.jsonl"
MANIFEST_PATH = FIXTURES / "public_set_manifest.json"


def test_load_public_set_maps_entities_and_languages() -> None:
    samples = load_public_set(SAMPLE_PATH, manifest_path=MANIFEST_PATH)
    assert [s.id for s in samples] == ["p-001", "p-002", "p-003", "p-004"]
    assert [s.split for s in samples] == [Split.TEST] * 4
    assert samples[0].spans[0].identifier_type == IdentifierType.PAN
    assert samples[1].spans[0].identifier_type == IdentifierType.PHONE
    assert samples[2].spans[0].identifier_type == IdentifierType.UPI
    assert samples[1].language == Language.EN
    assert samples[2].language == Language.HINGLISH
    assert samples[3].spans == []


def test_load_public_set_rejects_language_not_in_manifest(tmp_path: Path) -> None:
    data = tmp_path / "bad.jsonl"
    data.write_text('{"text": "x", "language": "fr", "entities": []}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="fr"):
        load_public_set(data, manifest_path=MANIFEST_PATH)


def test_load_public_set_rejects_unknown_language_without_manifest(tmp_path: Path) -> None:
    data = tmp_path / "bad.jsonl"
    data.write_text('{"text": "x", "language": "fr", "entities": []}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="unknown language"):
        load_public_set(data)
