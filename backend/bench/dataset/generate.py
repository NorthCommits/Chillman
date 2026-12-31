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

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DATASET_PATH = DATA_DIR / "dataset.jsonl"

_PLACEHOLDER_RE = re.compile(r"\{([A-Z_]+)(?::([a-z]+))?\}")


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


def _expand_plan() -> list[TemplateEntry]:
    plan: list[TemplateEntry] = []
    for entry in CLEAN_TEMPLATES:
        plan.extend([entry] * 5)
    for entry in PII_TEMPLATES:
        plan.extend([entry] * 4)
    return plan


def generate(seed: int) -> list[Sample]:
    plan = _expand_plan()
    if len(plan) != TOTAL_SIZE:
        raise RuntimeError(
            f"template plan produced {len(plan)} entries, expected {TOTAL_SIZE}"
        )
    rng = random.Random(seed)
    rng.shuffle(plan)
    samples: list[Sample] = []
    tune_count = 0
    test_count = 0
    for index, entry in enumerate(plan):
        text, spans = fill(entry.text, entry.language, rng)
        if index < TUNE_SIZE:
            tune_count += 1
            sample_id = f"u-{tune_count:03d}"
            split = Split.TUNE
        else:
            test_count += 1
            sample_id = f"t-{test_count:03d}"
            split = Split.TEST
        samples.append(
            Sample(
                id=sample_id,
                split=split,
                language=entry.language,
                text=text,
                spans=spans,
                tags=list(entry.tags),
            )
        )
    return samples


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
