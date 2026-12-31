import json
from pathlib import Path
from typing import NamedTuple

from app.detect.types import Detection, IdentifierType
from bench.models import Language, Sample, Split


_ENTITY_MAP: dict[str, IdentifierType] = {
    "pan": IdentifierType.PAN,
    "aadhaar": IdentifierType.AADHAAR,
    "indian_phone": IdentifierType.PHONE,
    "phone": IdentifierType.PHONE,
    "email": IdentifierType.EMAIL,
    "upi": IdentifierType.UPI,
    "upi_id": IdentifierType.UPI,
    "ifsc": IdentifierType.IFSC,
    "bank_account": IdentifierType.BANK_ACCOUNT,
}

_LANGUAGE_MAP: dict[str, Language] = {
    "en": Language.EN,
    "en-IN": Language.EN,
    "hi": Language.HI,
    "hi-Latn": Language.HINGLISH,
    "code-mixed-IN": Language.HINGLISH,
}


PUBLIC_SET_LICENCE = "CC0-1.0"


class PublicSetLoad(NamedTuple):
    samples: list[Sample]
    skipped: int


def _manifest_languages(manifest_path: Path | None) -> set[str] | None:
    if manifest_path is None or not manifest_path.exists():
        return None
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw = payload.get("languages") or payload.get("language") or []
    if isinstance(raw, str):
        return {raw}
    if isinstance(raw, dict):
        return {str(code) for code in raw.keys()}
    return {str(code) for code in raw}


def load_public_set(path: Path, manifest_path: Path | None = None) -> PublicSetLoad:
    allowed = _manifest_languages(manifest_path)
    samples: list[Sample] = []
    skipped = 0
    position = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        position += 1
        language_code = record.get("language", "")
        if allowed is not None and language_code not in allowed:
            skipped += 1
            continue
        if language_code not in _LANGUAGE_MAP:
            skipped += 1
            continue
        language = _LANGUAGE_MAP[language_code]
        spans: list[Detection] = []
        for entity in record.get("entities", []):
            identifier_type = _ENTITY_MAP.get(entity.get("type", ""))
            if identifier_type is None:
                continue
            spans.append(
                Detection(
                    identifier_type=identifier_type,
                    start=entity["start"],
                    end=entity["end"],
                )
            )
        samples.append(
            Sample(
                id=f"p-{position:03d}",
                split=Split.TEST,
                language=language,
                text=record["text"],
                spans=spans,
                tags=[record.get("category", "public")],
            )
        )
    return PublicSetLoad(samples=samples, skipped=skipped)
