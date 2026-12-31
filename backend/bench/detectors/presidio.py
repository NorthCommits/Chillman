from app.detect.types import Detection, IdentifierType


_PRESIDIO_TO_IDENTIFIER: dict[str, IdentifierType] = {
    "IN_AADHAAR": IdentifierType.AADHAAR,
    "IN_PAN": IdentifierType.PAN,
    "PHONE_NUMBER": IdentifierType.PHONE,
    "EMAIL_ADDRESS": IdentifierType.EMAIL,
}


class PresidioBenchDetector:
    name = "presidio"
    supported_types: frozenset[IdentifierType] = frozenset(_PRESIDIO_TO_IDENTIFIER.values())
    cost_per_1000_usd = 0.0

    def __init__(self) -> None:
        from presidio_analyzer import AnalyzerEngine
        from presidio_analyzer.nlp_engine import NlpEngineProvider
        from presidio_analyzer.predefined_recognizers import (
            InAadhaarRecognizer,
            InPanRecognizer,
        )

        nlp_engine = NlpEngineProvider(
            nlp_configuration={
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
            }
        ).create_engine()
        self._analyzer = AnalyzerEngine(nlp_engine=nlp_engine)
        self._analyzer.registry.add_recognizer(InAadhaarRecognizer())
        self._analyzer.registry.add_recognizer(InPanRecognizer())
        self._entities = list(_PRESIDIO_TO_IDENTIFIER.keys())

    def detect(self, text: str) -> list[Detection]:
        results = self._analyzer.analyze(
            text=text, language="en", entities=self._entities
        )
        detections: list[Detection] = []
        for result in results:
            identifier_type = _PRESIDIO_TO_IDENTIFIER.get(result.entity_type)
            if identifier_type is None:
                continue
            detections.append(
                Detection(
                    identifier_type=identifier_type,
                    start=result.start,
                    end=result.end,
                )
            )
        return detections
