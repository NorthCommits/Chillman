import json
from pathlib import Path

from app.detect.types import Detection, IdentifierType
from bench.models import Language, Sample, Split


_ENTITY_MAP: dict[str, IdentifierType] = {
    "pan": IdentifierType.PAN,
    "aadhaar": IdentifierType.AADHAAR,
    "indian_phone": IdentifierType.PHONE,
    "phone": IdentifierType.PHONE,
    "email": IdentifierType.EMAIL,
    "upi": IdentifierType.UPI,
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


def load_public_set(path: Path) -> list[Sample]:
    samples: list[Sample] = []
    position = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        position += 1
        language = _LANGUAGE_MAP.get(record.get("language", ""), Language.EN)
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
    return samples
