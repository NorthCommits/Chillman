import hashlib
import json
import random
import re
from pathlib import Path

from app.detect.types import Detection, IdentifierType
from bench.dataset.templates import CLEAN_TEMPLATES, PII_TEMPLATES, TemplateEntry
from bench.dataset.values import make_value
from bench.models import Language, Sample, Split


DEFAULT_SEED = 7
TUNE_SIZE = 100
TEST_SIZE = 200
TOTAL_SIZE = TUNE_SIZE + TEST_SIZE
PII_COPIES = 2

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DATASET_PATH = DATA_DIR / "dataset.jsonl"

_PLACEHOLDER_RE = re.compile(r"\{([A-Z_]+)(?::([a-z0-9]+))?\}")


def fill(
    template: str, language: Language, rng: random.Random
) -> tuple[str, list[Detection]]:
    del language
    parts: list[str] = []
    detections: list[Detection] = []
    cursor = 0
    position = 0
    for match in _PLACEHOLDER_RE.finditer(template):
        prefix = template[cursor:match.start()]
        parts.append(prefix)
        position += len(prefix)
        identifier_type = IdentifierType(match.group(1))
        style = match.group(2) or "plain"
        value = make_value(identifier_type, rng, style)
        parts.append(value)
        detections.append(
            Detection(
                identifier_type=identifier_type,
                start=position,
                end=position + len(value),
            )
        )
        position += len(value)
        cursor = match.end()
    parts.append(template[cursor:])
    return "".join(parts), detections


def _templates_for_split(split: Split) -> list[TemplateEntry]:
    expanded: list[TemplateEntry] = []
    for entry in CLEAN_TEMPLATES:
        if entry.split == split:
            expanded.append(entry)
    for entry in PII_TEMPLATES:
        if entry.split == split:
            expanded.extend([entry] * PII_COPIES)
    return expanded


def generate(seed: int) -> list[Sample]:
    return [sample for sample, _ in generate_with_sources(seed)]


def generate_with_sources(seed: int) -> list[tuple[Sample, TemplateEntry]]:
    rng = random.Random(seed)
    tune_plan = _templates_for_split(Split.TUNE)
    test_plan = _templates_for_split(Split.TEST)
    if len(tune_plan) != TUNE_SIZE:
        raise RuntimeError(
            f"tune plan produced {len(tune_plan)} entries, expected {TUNE_SIZE}"
        )
    if len(test_plan) != TEST_SIZE:
        raise RuntimeError(
            f"test plan produced {len(test_plan)} entries, expected {TEST_SIZE}"
        )
    rng.shuffle(tune_plan)
    rng.shuffle(test_plan)
    results: list[tuple[Sample, TemplateEntry]] = []
    for position, entry in enumerate(tune_plan, start=1):
        text, spans = fill(entry.text, entry.language, rng)
        sample = Sample(
            id=f"u-{position:03d}",
            split=Split.TUNE,
            language=entry.language,
            text=text,
            spans=spans,
            tags=list(entry.tags),
        )
        results.append((sample, entry))
    for position, entry in enumerate(test_plan, start=1):
        text, spans = fill(entry.text, entry.language, rng)
        sample = Sample(
            id=f"t-{position:03d}",
            split=Split.TEST,
            language=entry.language,
            text=text,
            spans=spans,
            tags=list(entry.tags),
        )
        results.append((sample, entry))
    return results


def load_dataset(path: Path) -> list[Sample]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Sample.model_validate_json(line) for line in lines if line.strip()]


def test_split_sha256(path: Path) -> str:
    samples = load_dataset(path)
    test_samples = sorted(
        (sample for sample in samples if sample.split == Split.TEST),
        key=lambda sample: sample.id,
    )
    canonical_lines = [
        json.dumps(sample.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
        for sample in test_samples
    ]
    payload = "\n".join(canonical_lines).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


test_split_sha256.__test__ = False


def _write_dataset(samples: list[Sample], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for sample in samples:
            handle.write(sample.model_dump_json() + "\n")


def main() -> None:
    samples = generate(seed=DEFAULT_SEED)
    _write_dataset(samples, DATASET_PATH)


if __name__ == "__main__":
    main()
