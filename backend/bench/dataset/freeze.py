from pathlib import Path

from bench.dataset.generate import DATASET_PATH, test_split_sha256


FROZEN_PATH = DATASET_PATH.parent / "test.sha256"


def main() -> None:
    digest = test_split_sha256(DATASET_PATH)
    Path(FROZEN_PATH).write_text(digest + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
