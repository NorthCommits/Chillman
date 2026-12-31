from app.detect.rules import RuleDetector
from app.detect.types import Detection, IdentifierType


class ChilmanBenchDetector:
    name = "chilman_rules"
    supported_types: frozenset[IdentifierType] = frozenset(IdentifierType)
    cost_per_1000_usd = 0.0

    def __init__(self) -> None:
        self._detector = RuleDetector()

    def detect(self, text: str) -> list[Detection]:
        return self._detector.detect(text)
