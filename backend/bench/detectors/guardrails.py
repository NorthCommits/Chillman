import hashlib
import json
import sys
import time
from typing import Any, Literal

from botocore.exceptions import (
    ClientError,
    EndpointConnectionError,
    NoCredentialsError,
    PartialCredentialsError,
)

from app.detect.types import Detection, IdentifierType
from bench.detectors.base import DetectorUnavailable


Mode = Literal["builtin", "custom"]

_BUILTIN_PII_MAP: dict[str, IdentifierType] = {
    "EMAIL": IdentifierType.EMAIL,
    "PHONE": IdentifierType.PHONE,
}

_CUSTOM_REGEX_MAP: dict[str, IdentifierType] = {
    "pan": IdentifierType.PAN,
    "aadhaar": IdentifierType.AADHAAR,
    "upi": IdentifierType.UPI,
    "ifsc": IdentifierType.IFSC,
    "bank_account": IdentifierType.BANK_ACCOUNT,
}

_DIGIT_CLASS = r"[0-9\u0966-\u096F]"

_CUSTOM_REGEXES: list[dict[str, str]] = [
    {"name": "pan", "pattern": rf"[A-Z]{{5}}{_DIGIT_CLASS}{{4}}[A-Z]"},
    {
        "name": "aadhaar",
        "pattern": rf"{_DIGIT_CLASS}{{4}}[\s-]?{_DIGIT_CLASS}{{4}}[\s-]?{_DIGIT_CLASS}{{4}}",
    },
    {"name": "upi", "pattern": r"[a-z0-9._-]+@[a-z]+"},
    {"name": "ifsc", "pattern": r"[A-Z]{4}0[A-Z0-9]{6}"},
    {"name": "bank_account", "pattern": rf"{_DIGIT_CLASS}{{10,16}}"},
]

_UNAVAILABLE_CODES = frozenset(
    {
        "AccessDeniedException",
        "SubscriptionRequiredException",
        "ThrottlingException",
    }
)

_GUARDRAIL_NAME_PREFIX = "chilman-bench"
_READY_POLL_SECONDS = 1.0
_READY_MAX_SECONDS = 60.0


def _pii_entry(entity_type: str) -> dict[str, Any]:
    return {
        "type": entity_type,
        "action": "ANONYMIZE",
        "inputAction": "ANONYMIZE",
        "inputEnabled": True,
    }


def _regex_entry(name: str, pattern: str) -> dict[str, Any]:
    return {
        "name": name,
        "pattern": pattern,
        "action": "ANONYMIZE",
        "inputAction": "ANONYMIZE",
        "inputEnabled": True,
    }


class GuardrailsBenchDetector:
    cost_per_1000_usd = 0.10

    def __init__(
        self,
        mode: Mode,
        admin_client: Any = None,
        runtime_client: Any = None,
        poll_seconds: float = _READY_POLL_SECONDS,
        max_wait_seconds: float = _READY_MAX_SECONDS,
    ) -> None:
        if mode not in ("builtin", "custom"):
            raise ValueError(f"unknown mode: {mode}")
        self._mode: Mode = mode
        self.name = "guardrails" if mode == "builtin" else "guardrails_custom"
        if mode == "builtin":
            self.supported_types = frozenset(_BUILTIN_PII_MAP.values())
        else:
            self.supported_types = frozenset(
                set(_BUILTIN_PII_MAP.values()) | set(_CUSTOM_REGEX_MAP.values())
            )
        if admin_client is None:
            import boto3

            admin_client = boto3.client("bedrock", region_name="ap-south-1")
        if runtime_client is None:
            import boto3

            runtime_client = boto3.client("bedrock-runtime", region_name="ap-south-1")
        self._admin = admin_client
        self._runtime = runtime_client
        self._guardrail_id: str | None = None
        self._poll_seconds = poll_seconds
        self._max_wait_seconds = max_wait_seconds

    def _config(self) -> dict[str, Any]:
        pii_config = [_pii_entry(t) for t in _BUILTIN_PII_MAP.keys()]
        regex_config = (
            [_regex_entry(r["name"], r["pattern"]) for r in _CUSTOM_REGEXES]
            if self._mode == "custom"
            else []
        )
        sip: dict[str, Any] = {"piiEntitiesConfig": pii_config}
        if regex_config:
            sip["regexesConfig"] = regex_config
        return sip

    def cache_fingerprint(self) -> str:
        payload = json.dumps(self._config(), sort_keys=True).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()[:10]

    def _wait_ready(self) -> None:
        deadline = time.monotonic() + self._max_wait_seconds
        while True:
            response = self._admin.get_guardrail(
                guardrailIdentifier=self._guardrail_id,
                guardrailVersion="DRAFT",
            )
            status = response.get("status", "")
            if status == "READY":
                return
            if status == "FAILED":
                raise DetectorUnavailable("GuardrailFailed")
            if time.monotonic() >= deadline:
                raise DetectorUnavailable("GuardrailNotReady")
            time.sleep(self._poll_seconds)

    def __enter__(self) -> "GuardrailsBenchDetector":
        try:
            response = self._admin.create_guardrail(
                name=f"{_GUARDRAIL_NAME_PREFIX}-{self._mode}",
                blockedInputMessaging="blocked",
                blockedOutputsMessaging="blocked",
                sensitiveInformationPolicyConfig=self._config(),
            )
        except (NoCredentialsError, PartialCredentialsError) as error:
            raise DetectorUnavailable("NoCredentials") from error
        except EndpointConnectionError as error:
            raise DetectorUnavailable("EndpointConnectionError") from error
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code", "ClientError")
            if code in _UNAVAILABLE_CODES:
                raise DetectorUnavailable(code) from error
            raise
        self._guardrail_id = response["guardrailId"]
        self._wait_ready()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._guardrail_id is None:
            return
        try:
            self._admin.delete_guardrail(guardrailIdentifier=self._guardrail_id)
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code", "ClientError")
            print(
                f"guardrails teardown: delete_guardrail {self._guardrail_id} "
                f"failed ({code}); may need manual cleanup in ap-south-1",
                file=sys.stderr,
            )
        self._guardrail_id = None

    def detect(self, text: str) -> list[Detection]:
        if self._guardrail_id is None:
            raise RuntimeError("GuardrailsBenchDetector must be used as a context manager")
        try:
            response = self._runtime.apply_guardrail(
                guardrailIdentifier=self._guardrail_id,
                guardrailVersion="DRAFT",
                source="INPUT",
                content=[{"text": {"text": text}}],
            )
        except (NoCredentialsError, PartialCredentialsError) as error:
            raise DetectorUnavailable("NoCredentials") from error
        except EndpointConnectionError as error:
            raise DetectorUnavailable("EndpointConnectionError") from error
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code", "ClientError")
            if code in _UNAVAILABLE_CODES:
                raise DetectorUnavailable(code) from error
            raise

        assessments = response.get("assessments", [])
        if not assessments:
            return []
        sip = assessments[0].get("sensitiveInformationPolicy") or {}
        detections: list[Detection] = []
        for entry in sip.get("piiEntities", []):
            identifier_type = _BUILTIN_PII_MAP.get(entry.get("type", ""))
            if identifier_type is None:
                continue
            detections.extend(_spans_for(text, entry.get("match", ""), identifier_type))
        for entry in sip.get("regexes", []):
            if self._mode != "custom":
                continue
            identifier_type = _CUSTOM_REGEX_MAP.get(entry.get("name", ""))
            if identifier_type is None:
                continue
            detections.extend(_spans_for(text, entry.get("match", ""), identifier_type))
        return detections


def _spans_for(text: str, match: str, identifier_type: IdentifierType) -> list[Detection]:
    if not match:
        return []
    result: list[Detection] = []
    cursor = 0
    while True:
        index = text.find(match, cursor)
        if index < 0:
            break
        result.append(
            Detection(
                identifier_type=identifier_type,
                start=index,
                end=index + len(match),
            )
        )
        cursor = index + 1
    return result
