from typing import Protocol

from app.detect.types import Detection, IdentifierType


class BenchDetector(Protocol):
    name: str
    supported_types: frozenset[IdentifierType]
    cost_per_1000_usd: float

    def detect(self, text: str) -> list[Detection]: ...


class DetectorUnavailable(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason
