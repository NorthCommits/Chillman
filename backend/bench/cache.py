import hashlib
import json
from pathlib import Path

from app.detect.types import Detection
from bench.detectors.base import BenchDetector, DetectorUnavailable


class CachedDetector:
    def __init__(self, inner: BenchDetector, cache_dir: Path) -> None:
        self._inner = inner
        self.name = inner.name
        self.supported_types = inner.supported_types
        self.cost_per_1000_usd = inner.cost_per_1000_usd
        self._cache_dir = cache_dir
        self._cache_file = cache_dir / f"{inner.name}.jsonl"
        self._memory: dict[str, list[Detection]] = {}
        self._load()

    def _load(self) -> None:
        if not self._cache_file.exists():
            return
        for line in self._cache_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            detections = [Detection.model_validate(d) for d in record["detections"]]
            self._memory[record["text_sha"]] = detections

    def detect(self, text: str) -> list[Detection]:
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if key in self._memory:
            return list(self._memory[key])
        try:
            detections = self._inner.detect(text)
        except DetectorUnavailable:
            raise
        self._memory[key] = detections
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        with self._cache_file.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "text_sha": key,
                        "detections": [d.model_dump(mode="json") for d in detections],
                    }
                )
                + "\n"
            )
        return detections
