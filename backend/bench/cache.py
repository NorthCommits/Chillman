import hashlib
import json
import time
from pathlib import Path

from app.detect.types import Detection, IdentifierType
from bench.detectors.base import BenchDetector, DetectorUnavailable


class CachedDetector:
    def __init__(self, inner: BenchDetector, cache_dir: Path) -> None:
        self._inner = inner
        self.name = inner.name
        self.supported_types: frozenset[IdentifierType] = inner.supported_types
        self.cost_per_1000_usd = inner.cost_per_1000_usd
        self._cache_dir = cache_dir
        fingerprint = getattr(inner, "cache_fingerprint", None)
        suffix = f"-{fingerprint()}" if callable(fingerprint) else ""
        self._cache_file = cache_dir / f"{inner.name}{suffix}.jsonl"
        self._memory: dict[str, tuple[list[Detection], float]] = {}
        self.last_latency_ms: float = 0.0
        self._load()

    def _load(self) -> None:
        if not self._cache_file.exists():
            return
        for line in self._cache_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            detections = [Detection.model_validate(d) for d in record["detections"]]
            latency_ms = float(record.get("latency_ms", 0.0))
            self._memory[record["text_sha"]] = (detections, latency_ms)

    def detect(self, text: str) -> list[Detection]:
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        cached = self._memory.get(key)
        if cached is not None:
            detections, latency_ms = cached
            self.last_latency_ms = latency_ms
            return list(detections)
        start = time.perf_counter()
        try:
            detections = self._inner.detect(text)
        except DetectorUnavailable:
            raise
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        self.last_latency_ms = elapsed_ms
        self._memory[key] = (detections, elapsed_ms)
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        with self._cache_file.open("a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "text_sha": key,
                        "detections": [d.model_dump(mode="json") for d in detections],
                        "latency_ms": elapsed_ms,
                    }
                )
                + "\n"
            )
        return detections
