import re
import subprocess
import sys
from pathlib import Path

from app.detect.types import IdentifierType
from bench.dataset.generate import DATASET_PATH, load_dataset


BACKEND_ROOT = Path(__file__).resolve().parents[2]
REVIEW_PATH = BACKEND_ROOT / "bench" / ".cache" / "review.md"


def _run_review() -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "bench.dataset.review"],
        cwd=BACKEND_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )


def test_review_writes_sheet_with_headings() -> None:
    if REVIEW_PATH.exists():
        REVIEW_PATH.unlink()
    _run_review()
    assert REVIEW_PATH.exists()
    body = REVIEW_PATH.read_text(encoding="utf-8")
    assert "## tune" in body
    assert "## test" in body
    assert "### en" in body
    assert "### hi" in body
    assert "### hinglish" in body
    assert "u-001" in body
    assert "t-001" in body


def test_review_lists_pan_slice_for_pan_sample() -> None:
    if not REVIEW_PATH.exists():
        _run_review()
    body = REVIEW_PATH.read_text(encoding="utf-8")
    samples = load_dataset(DATASET_PATH)
    plain_pan = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
    found_one = False
    for sample in samples:
        for span in sample.spans:
            if span.identifier_type != IdentifierType.PAN:
                continue
            slice_text = sample.text[span.start : span.end]
            if plain_pan.fullmatch(slice_text):
                assert slice_text in body
                assert "PAN" in body
                found_one = True
                break
        if found_one:
            break
    assert found_one, "dataset must have at least one plain PAN sample"
