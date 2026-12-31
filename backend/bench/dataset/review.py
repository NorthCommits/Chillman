from pathlib import Path

from bench.dataset.generate import DATASET_PATH, load_dataset
from bench.models import Language, Sample, Split


OUTPUT_PATH = Path(__file__).resolve().parents[1] / ".cache" / "review.md"

_SPLIT_ORDER: tuple[Split, ...] = (Split.TUNE, Split.TEST)
_LANGUAGE_ORDER: tuple[Language, ...] = (Language.EN, Language.HI, Language.HINGLISH)


def _format_sample(sample: Sample) -> str:
    lines = [f"- id: `{sample.id}`", "", "```", sample.text, "```"]
    if not sample.spans:
        lines.append("no labelled spans")
    else:
        for span in sample.spans:
            slice_text = sample.text[span.start : span.end]
            lines.append(
                f"- IdentifierType.{span.identifier_type.name} at [{span.start}, {span.end}): \"{slice_text}\""
            )
    lines.append("")
    return "\n".join(lines)


def render(samples: list[Sample]) -> str:
    out: list[str] = ["# Dataset review", ""]
    for split in _SPLIT_ORDER:
        out.append(f"## {split.value}")
        out.append("")
        for language in _LANGUAGE_ORDER:
            subset = [
                sample
                for sample in samples
                if sample.split == split and sample.language == language
            ]
            out.append(f"### {language.value}")
            out.append("")
            if not subset:
                out.append("_no samples_")
                out.append("")
                continue
            for sample in subset:
                out.append(_format_sample(sample))
    return "\n".join(out).rstrip() + "\n"


def main() -> None:
    samples = load_dataset(DATASET_PATH)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(render(samples), encoding="utf-8")


if __name__ == "__main__":
    main()
