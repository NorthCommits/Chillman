from typing import Any

from botocore.exceptions import (
    ClientError,
    EndpointConnectionError,
    NoCredentialsError,
    PartialCredentialsError,
)

from app.detect.types import Detection, IdentifierType
from bench.detectors.base import DetectorUnavailable


_ENTITY_MAP: dict[str, IdentifierType] = {
    "IN_AADHAAR": IdentifierType.AADHAAR,
    "IN_PERMANENT_ACCOUNT_NUMBER": IdentifierType.PAN,
    "PHONE": IdentifierType.PHONE,
    "EMAIL": IdentifierType.EMAIL,
}

_UNAVAILABLE_CODES = frozenset(
    {"AccessDeniedException", "SubscriptionRequiredException", "ThrottlingException"}
)


class ComprehendBenchDetector:
    name = "comprehend"
    supported_types: frozenset[IdentifierType] = frozenset(
        {IdentifierType.AADHAAR, IdentifierType.PAN, IdentifierType.PHONE, IdentifierType.EMAIL}
    )
    cost_per_1000_usd = 0.3

    def __init__(self, client: Any = None) -> None:
        if client is None:
            import boto3

            client = boto3.client("comprehend", region_name="ap-south-1")
        self._client = client

    def detect(self, text: str) -> list[Detection]:
        try:
            response = self._client.detect_pii_entities(Text=text, LanguageCode="en")
        except (NoCredentialsError, PartialCredentialsError) as error:
            raise DetectorUnavailable("NoCredentials") from error
        except EndpointConnectionError as error:
            raise DetectorUnavailable("EndpointConnectionError") from error
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code", "ClientError")
            if code in _UNAVAILABLE_CODES:
                raise DetectorUnavailable(code) from error
            raise
        detections: list[Detection] = []
        for entity in response.get("Entities", []):
            identifier_type = _ENTITY_MAP.get(entity.get("Type", ""))
            if identifier_type is None:
                continue
            detections.append(
                Detection(
                    identifier_type=identifier_type,
                    start=entity["BeginOffset"],
                    end=entity["EndOffset"],
                )
            )
        return detections
