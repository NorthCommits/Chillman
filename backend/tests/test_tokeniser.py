from app.detect.types import Detection, IdentifierType
from app.tokens.tokeniser import (
    RestoreResult,
    TokenMapping,
    TokenSession,
    find_tokens,
    restore,
    tokenise,
)


def _pan(value: str, start: int = 0) -> Detection:
    return Detection(identifier_type=IdentifierType.PAN, start=start, end=start + len(value))


def test_same_value_gets_same_token_twice():
    session = TokenSession(existing=[])
    text = "PAN ABCPE1234F and again ABCPE1234F"
    detections = [
        Detection(identifier_type=IdentifierType.PAN, start=4, end=14),
        Detection(identifier_type=IdentifierType.PAN, start=25, end=35),
    ]
    masked = tokenise(text, detections, session, reserved=set())
    assert masked == "PAN <PAN_1> and again <PAN_1>"
    assert len(session.new_mappings) == 1


def test_second_value_gets_next_number():
    session = TokenSession(existing=[])
    text = "ABCPE1234F XYZPE5678K"
    detections = [
        Detection(identifier_type=IdentifierType.PAN, start=0, end=10),
        Detection(identifier_type=IdentifierType.PAN, start=11, end=21),
    ]
    masked = tokenise(text, detections, session, reserved=set())
    assert masked == "<PAN_1> <PAN_2>"


def test_reserved_tokens_are_not_reissued():
    session = TokenSession(existing=[])
    text = "ABCPE1234F"
    detections = [Detection(identifier_type=IdentifierType.PAN, start=0, end=10)]
    masked = tokenise(text, detections, session, reserved={"<PAN_1>"})
    assert masked == "<PAN_2>"


def test_user_typed_token_is_not_swapped():
    session = TokenSession(existing=[TokenMapping(token="<AADHAAR_1>", identifier_type=IdentifierType.AADHAAR, value="2341 2341 2346")])
    text = "my fake id is <AADHAAR_1>"
    masked = tokenise(text, detections=[], session=session, reserved={"<AADHAAR_1>"})
    assert masked == "my fake id is <AADHAAR_1>"
    assert "2341 2341 2346" not in masked


def test_restore_round_trip():
    text = "Noted <PAN_1>"
    mappings = [TokenMapping(token="<PAN_1>", identifier_type=IdentifierType.PAN, value="ABCPE1234F")]
    result = restore(text, mappings, reserved=set())
    assert result.text == "Noted ABCPE1234F"
    assert result.unknown_tokens == []


def test_restore_flags_reshaped_token_as_unknown():
    text = "Noted < PAN_1 >"
    mappings = [TokenMapping(token="<PAN_1>", identifier_type=IdentifierType.PAN, value="ABCPE1234F")]
    result = restore(text, mappings, reserved=set())
    assert result.text == "Noted < PAN_1 >"
    assert result.unknown_tokens == ["< PAN_1 >"]


def test_find_tokens_matches_both_shapes():
    tokens = find_tokens("fine <PAN_1> and reshaped < AADHAAR_2 > here")
    assert tokens == {"<PAN_1>", "< AADHAAR_2 >"}


def test_restore_leaves_user_typed_token_alone():
    reserved = {"<PAN_1>"}
    text = "You said <PAN_1>"
    mappings = [TokenMapping(token="<PAN_1>", identifier_type=IdentifierType.PAN, value="ABCPE1234F")]
    result = restore(text, mappings, reserved=reserved)
    assert result.text == "You said <PAN_1>"
    assert "ABCPE1234F" not in result.text
    assert result.unknown_tokens == ["<PAN_1>"]


def test_tokenise_and_restore_together_respect_reserved():
    session = TokenSession(
        existing=[TokenMapping(token="<PAN_1>", identifier_type=IdentifierType.PAN, value="ABCPE1234F")]
    )
    user_text = "my fake id is <PAN_1>"
    reserved = find_tokens(user_text)
    masked = tokenise(user_text, detections=[], session=session, reserved=reserved)
    assert masked == "my fake id is <PAN_1>"

    reply = "You said <PAN_1>"
    result = restore(reply, mappings=[TokenMapping(token="<PAN_1>", identifier_type=IdentifierType.PAN, value="ABCPE1234F")], reserved=reserved)
    assert result.text == "You said <PAN_1>"
    assert "ABCPE1234F" not in result.text


def test_restore_flags_wrong_case_as_unknown():
    text = "lower <pan_1> and <Pan_1>"
    mappings = [TokenMapping(token="<PAN_1>", identifier_type=IdentifierType.PAN, value="ABCPE1234F")]
    result = restore(text, mappings, reserved=set())
    assert result.text == text
    assert "ABCPE1234F" not in result.text
    assert "<pan_1>" in result.unknown_tokens
    assert "<Pan_1>" in result.unknown_tokens


def test_find_tokens_includes_wrong_case():
    tokens = find_tokens("<pan_1> and <AADHAAR_2> and <ifsc_3>")
    assert tokens == {"<pan_1>", "<AADHAAR_2>", "<ifsc_3>"}
