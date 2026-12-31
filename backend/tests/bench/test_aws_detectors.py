from datetime import UTC, datetime

import pytest
from botocore.stub import Stubber

from app.detect.types import IdentifierType
from bench.detectors.base import DetectorUnavailable
from bench.detectors.comprehend import ComprehendBenchDetector
from bench.detectors.guardrails import GuardrailsBenchDetector


def _make_comprehend_client():
    import boto3

    return boto3.client("comprehend", region_name="ap-south-1")


def _make_bedrock_admin():
    import boto3

    return boto3.client("bedrock", region_name="ap-south-1")


def _make_bedrock_runtime():
    import boto3

    return boto3.client("bedrock-runtime", region_name="ap-south-1")


def test_comprehend_maps_indian_entities() -> None:
    client = _make_comprehend_client()
    stubber = Stubber(client)
    text = "PAN ABCPE1234F and Aadhaar 422029729979"
    stubber.add_response(
        "detect_pii_entities",
        {
            "Entities": [
                {"Score": 0.99, "Type": "IN_PERMANENT_ACCOUNT_NUMBER", "BeginOffset": 4, "EndOffset": 14},
                {"Score": 0.99, "Type": "IN_AADHAAR", "BeginOffset": 27, "EndOffset": 39},
            ]
        },
        {"Text": text, "LanguageCode": "en"},
    )
    detector = ComprehendBenchDetector(client=client)
    with stubber:
        detections = detector.detect(text)
    stubber.assert_no_pending_responses()
    kinds = sorted((d.identifier_type, d.start, d.end) for d in detections)
    assert kinds == [
        (IdentifierType.AADHAAR, 27, 39),
        (IdentifierType.PAN, 4, 14),
    ]
    assert text[4:14] == "ABCPE1234F"
    assert text[27:39] == "422029729979"


def test_comprehend_drops_unmapped_entities() -> None:
    client = _make_comprehend_client()
    stubber = Stubber(client)
    text = "Jane Doe lives at some address and voted IN_VOTER"
    stubber.add_response(
        "detect_pii_entities",
        {
            "Entities": [
                {"Score": 0.9, "Type": "NAME", "BeginOffset": 0, "EndOffset": 8},
                {"Score": 0.9, "Type": "ADDRESS", "BeginOffset": 18, "EndOffset": 30},
                {"Score": 0.9, "Type": "IN_VOTER_NUMBER", "BeginOffset": 41, "EndOffset": 49},
                {"Score": 0.9, "Type": "IN_NREGA", "BeginOffset": 0, "EndOffset": 1},
            ]
        },
        {"Text": text, "LanguageCode": "en"},
    )
    detector = ComprehendBenchDetector(client=client)
    with stubber:
        detections = detector.detect(text)
    assert detections == []


def test_comprehend_devanagari_offsets_slice_back() -> None:
    client = _make_comprehend_client()
    stubber = Stubber(client)
    text = "आधार २३४१२३४१२३४६"
    stubber.add_response(
        "detect_pii_entities",
        {
            "Entities": [
                {"Score": 0.99, "Type": "IN_AADHAAR", "BeginOffset": 5, "EndOffset": 17},
            ]
        },
        {"Text": text, "LanguageCode": "en"},
    )
    detector = ComprehendBenchDetector(client=client)
    with stubber:
        detections = detector.detect(text)
    assert len(detections) == 1
    assert text[detections[0].start : detections[0].end] == "२३४१२३४१२३४६"


def test_comprehend_access_denied_raises_detector_unavailable() -> None:
    client = _make_comprehend_client()
    stubber = Stubber(client)
    stubber.add_client_error(
        "detect_pii_entities",
        service_error_code="AccessDeniedException",
        service_message="denied",
        http_status_code=400,
    )
    detector = ComprehendBenchDetector(client=client)
    with stubber:
        with pytest.raises(DetectorUnavailable) as exc:
            detector.detect("anything")
    assert exc.value.reason == "AccessDeniedException"


def _bedrock_create_response() -> dict:
    return {
        "guardrailId": "g-123",
        "guardrailArn": "arn:aws:bedrock:ap-south-1:000000000000:guardrail/g-123",
        "version": "DRAFT",
        "createdAt": datetime.now(UTC),
    }


def test_guardrails_config_sets_input_action_and_enabled_builtin() -> None:
    admin = _make_bedrock_admin()
    runtime = _make_bedrock_runtime()
    captured: dict = {}

    def _capture(params, **_):
        captured["params"] = params

    admin.meta.events.register("before-parameter-build.bedrock.CreateGuardrail", _capture)
    admin_stub = Stubber(admin)
    admin_stub.add_response("create_guardrail", _bedrock_create_response())
    admin_stub.add_response("delete_guardrail", {})
    runtime_stub = Stubber(runtime)

    with admin_stub, runtime_stub:
        with GuardrailsBenchDetector(mode="builtin", admin_client=admin, runtime_client=runtime):
            pass

    params = captured["params"]
    pii = params["sensitiveInformationPolicyConfig"]["piiEntitiesConfig"]
    assert pii, "builtin mode must register at least one piiEntitiesConfig entry"
    for entry in pii:
        assert entry["inputAction"] == "ANONYMIZE"
        assert entry["inputEnabled"] is True
    assert "regexesConfig" not in params["sensitiveInformationPolicyConfig"] or \
        params["sensitiveInformationPolicyConfig"]["regexesConfig"] == []


def test_guardrails_config_sets_input_action_and_enabled_custom() -> None:
    admin = _make_bedrock_admin()
    runtime = _make_bedrock_runtime()
    captured: dict = {}

    def _capture(params, **_):
        captured["params"] = params

    admin.meta.events.register("before-parameter-build.bedrock.CreateGuardrail", _capture)
    admin_stub = Stubber(admin)
    admin_stub.add_response("create_guardrail", _bedrock_create_response())
    admin_stub.add_response("delete_guardrail", {})
    runtime_stub = Stubber(runtime)

    with admin_stub, runtime_stub:
        with GuardrailsBenchDetector(mode="custom", admin_client=admin, runtime_client=runtime):
            pass

    params = captured["params"]
    pii = params["sensitiveInformationPolicyConfig"]["piiEntitiesConfig"]
    assert pii
    for entry in pii:
        assert entry["inputAction"] == "ANONYMIZE"
        assert entry["inputEnabled"] is True
    regexes = params["sensitiveInformationPolicyConfig"]["regexesConfig"]
    assert regexes, "custom mode must register at least one regexesConfig entry"
    names = {entry["name"] for entry in regexes}
    assert {"pan", "aadhaar", "upi", "ifsc", "bank_account"}.issubset(names)
    for entry in regexes:
        assert entry["inputAction"] == "ANONYMIZE"
        assert entry["inputEnabled"] is True


def test_guardrails_repeated_match_yields_two_detections() -> None:
    admin = _make_bedrock_admin()
    runtime = _make_bedrock_runtime()
    admin_stub = Stubber(admin)
    admin_stub.add_response("create_guardrail", _bedrock_create_response())
    admin_stub.add_response("delete_guardrail", {})
    runtime_stub = Stubber(runtime)
    text = "ping a@b.com and a@b.com again"
    runtime_stub.add_response(
        "apply_guardrail",
        {
            "usage": {
                "topicPolicyUnits": 0,
                "contentPolicyUnits": 0,
                "wordPolicyUnits": 0,
                "sensitiveInformationPolicyUnits": 1,
                "sensitiveInformationPolicyFreeUnits": 0,
                "contextualGroundingPolicyUnits": 0,
            },
            "action": "GUARDRAIL_INTERVENED",
            "outputs": [],
            "assessments": [
                {
                    "sensitiveInformationPolicy": {
                        "piiEntities": [
                            {"match": "a@b.com", "type": "EMAIL", "action": "ANONYMIZED"},
                        ],
                        "regexes": [],
                    }
                }
            ],
        },
    )

    with admin_stub, runtime_stub:
        with GuardrailsBenchDetector(mode="builtin", admin_client=admin, runtime_client=runtime) as detector:
            detections = detector.detect(text)

    email_detections = [d for d in detections if d.identifier_type == IdentifierType.EMAIL]
    assert len(email_detections) == 2
    spans = sorted((d.start, d.end) for d in email_detections)
    assert spans == [(5, 12), (17, 24)]
    assert text[5:12] == "a@b.com"
    assert text[17:24] == "a@b.com"


def test_guardrails_subscription_required_raises() -> None:
    admin = _make_bedrock_admin()
    runtime = _make_bedrock_runtime()
    admin_stub = Stubber(admin)
    admin_stub.add_response("create_guardrail", _bedrock_create_response())
    admin_stub.add_response("delete_guardrail", {})
    runtime_stub = Stubber(runtime)
    runtime_stub.add_client_error(
        "apply_guardrail",
        service_error_code="AccessDeniedException",
        service_message="subscription required",
        http_status_code=400,
    )

    with admin_stub, runtime_stub:
        with GuardrailsBenchDetector(mode="builtin", admin_client=admin, runtime_client=runtime) as detector:
            with pytest.raises(DetectorUnavailable) as exc:
                detector.detect("mail a@b.com")
    assert exc.value.reason == "AccessDeniedException"


def test_guardrails_custom_regex_match_maps_to_identifier_type() -> None:
    admin = _make_bedrock_admin()
    runtime = _make_bedrock_runtime()
    admin_stub = Stubber(admin)
    admin_stub.add_response("create_guardrail", _bedrock_create_response())
    admin_stub.add_response("delete_guardrail", {})
    runtime_stub = Stubber(runtime)
    text = "PAN ABCPE1234F here"
    runtime_stub.add_response(
        "apply_guardrail",
        {
            "usage": {
                "topicPolicyUnits": 0,
                "contentPolicyUnits": 0,
                "wordPolicyUnits": 0,
                "sensitiveInformationPolicyUnits": 1,
                "sensitiveInformationPolicyFreeUnits": 0,
                "contextualGroundingPolicyUnits": 0,
            },
            "action": "GUARDRAIL_INTERVENED",
            "outputs": [],
            "assessments": [
                {
                    "sensitiveInformationPolicy": {
                        "piiEntities": [],
                        "regexes": [
                            {"name": "pan", "match": "ABCPE1234F", "regex": "[A-Z]{5}\\d{4}[A-Z]", "action": "ANONYMIZED"},
                        ],
                    }
                }
            ],
        },
    )

    with admin_stub, runtime_stub:
        with GuardrailsBenchDetector(mode="custom", admin_client=admin, runtime_client=runtime) as detector:
            detections = detector.detect(text)

    assert len(detections) == 1
    assert detections[0].identifier_type == IdentifierType.PAN
    assert text[detections[0].start : detections[0].end] == "ABCPE1234F"
