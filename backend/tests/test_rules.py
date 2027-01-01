import pytest

from app.detect.rules import RuleDetector


@pytest.mark.parametrize("text, expected_type, expected_value", [
    ("mera aadhaar 2341 2341 2346 hai", "AADHAAR", "2341 2341 2346"),
    ("आधार २३४१२३४१२३४६", "AADHAAR", "२३४१२३४१२३४६"),
    ("PAN ABCPE1234F", "PAN", "ABCPE1234F"),
    ("call +91 98765-43210", "PHONE", "+91 98765-43210"),
    ("pay ravi.test@okaxis", "UPI", "ravi.test@okaxis"),
    ("mail ravi@example.com", "EMAIL", "ravi@example.com"),
    ("IFSC HDFC0001234", "IFSC", "HDFC0001234"),
    ("account number 123456789012345", "BANK_ACCOUNT", "123456789012345"),
])
def test_detects_identifier(text, expected_type, expected_value):
    [detection] = RuleDetector().detect(text)
    assert detection.identifier_type == expected_type
    assert text[detection.start:detection.end] == expected_value


def test_ignores_order_number():
    assert RuleDetector().detect("order id 234123412345") == []


@pytest.mark.parametrize("text, expected_value", [
    ("call 9876543210", "9876543210"),
    ("call 91-9876543210", "91-9876543210"),
    ("call 0 98765 43210", "0 98765 43210"),
    ("call +91-98765-43210", "+91-98765-43210"),
    ("call ९८७६५४३२१०", "९८७६५४३२१०"),
    ("call +९१ ९८७६५ ४३२१०", "+९१ ९८७६५ ४३२१०"),
])
def test_phone_variants(text, expected_value):
    [detection] = RuleDetector().detect(text)
    assert detection.identifier_type == "PHONE"
    assert text[detection.start:detection.end] == expected_value


@pytest.mark.parametrize("text", [
    "transaction 12345987654321099",
    "ref 598765432109",
])
def test_phone_rejects_inside_longer_digit_run(text):
    for detection in RuleDetector().detect(text):
        assert detection.identifier_type != "PHONE"


def test_phone_rejects_5_prefix():
    assert RuleDetector().detect("call 5876543210") == []


@pytest.mark.parametrize("text, expected_value", [
    ("aadhaar 2341-2341-2346", "2341-2341-2346"),
    ("aadhaar 2341--2341  2346", "2341--2341  2346"),
    ("आधार २३४१-२३४१-२३४६", "२३४१-२३४१-२३४६"),
])
def test_aadhaar_separators(text, expected_value):
    [detection] = RuleDetector().detect(text)
    assert detection.identifier_type == "AADHAAR"
    assert text[detection.start:detection.end] == expected_value


def test_aadhaar_rejects_inside_longer_digit_run():
    for detection in RuleDetector().detect("ref 23412341234612345"):
        assert detection.identifier_type != "AADHAAR"


@pytest.mark.parametrize("text, expected_type, expected_value", [
    ("pan abcpe1234f", "PAN", "abcpe1234f"),
    ("PAN AbCpE1234f", "PAN", "AbCpE1234f"),
    ("ifsc hdfc0001234", "IFSC", "hdfc0001234"),
    ("IFSC HdFc0001234", "IFSC", "HdFc0001234"),
])
def test_pan_and_ifsc_any_case(text, expected_type, expected_value):
    [detection] = RuleDetector().detect(text)
    assert detection.identifier_type == expected_type
    assert text[detection.start:detection.end] == expected_value


def test_bank_account_devanagari_context():
    [detection] = RuleDetector().detect("खाता 123456789012345")
    assert detection.identifier_type == "BANK_ACCOUNT"


def test_bank_account_40_char_window():
    text = "your long account number for the vendor is 123456789012"
    [detection] = RuleDetector().detect(text)
    assert detection.identifier_type == "BANK_ACCOUNT"
    assert text[detection.start:detection.end] == "123456789012"


@pytest.mark.parametrize("text, expected_type, expected_value", [
    ("mail ravi@example.com.", "EMAIL", "ravi@example.com"),
    ("mail ravi@example.com!", "EMAIL", "ravi@example.com"),
    ("pay ravi.test@okaxis,", "UPI", "ravi.test@okaxis"),
    ('pay "ravi.test@okaxis"', "UPI", "ravi.test@okaxis"),
])
def test_email_and_upi_strip_trailing_punctuation(text, expected_type, expected_value):
    [detection] = RuleDetector().detect(text)
    assert detection.identifier_type == expected_type
    assert text[detection.start:detection.end] == expected_value


@pytest.mark.parametrize("text, expected_value", [
    ("my id is 2341-2341-2346", "2341-2341-2346"),
    ("my id is २३४१-२३४१-२३४६", "२३४१-२३४१-२३४६"),
])
def test_aadhaar_verhoeff_without_context_word(text, expected_value):
    [detection] = RuleDetector().detect(text)
    assert detection.identifier_type == "AADHAAR"
    assert text[detection.start:detection.end] == expected_value


def test_phone_rejects_after_side_digit_run():
    for detection in RuleDetector().detect("call 987654321012345"):
        assert detection.identifier_type != "PHONE"


@pytest.mark.parametrize("text", [
    "खाते 123456789012345",
    "खातों 123456789012345",
    "खाते में 123456789012345 जमा करो",
])
def test_bank_account_devanagari_inflected_context(text):
    detections = RuleDetector().detect(text)
    bank_hits = [d for d in detections if d.identifier_type == "BANK_ACCOUNT"]
    assert len(bank_hits) == 1
    assert text[bank_hits[0].start:bank_hits[0].end] == "123456789012345"


def test_upi_requires_letter_after_at():
    assert RuleDetector().detect("cost@2026Q4 budget review") == []


def test_upi_letter_start_still_detected():
    [detection] = RuleDetector().detect("pay ravi.test@okaxis")
    assert detection.identifier_type == "UPI"


@pytest.mark.parametrize("text, expected_value", [
    ("mail ravi.k@163.com now", "ravi.k@163.com"),
    ("mail accounts@3m.com today", "accounts@3m.com"),
    ("mail ravi@1stcorp.co.in", "ravi@1stcorp.co.in"),
])
def test_email_digit_led_domain_is_still_email(text, expected_value):
    [detection] = RuleDetector().detect(text)
    assert detection.identifier_type == "EMAIL"
    assert text[detection.start:detection.end] == expected_value


@pytest.mark.parametrize("text", [
    "my id is 000000000000 ok",
    "my id is 111111111111 ok",
    "ref 999999999999 only",
])
def test_twelve_identical_digits_without_aadhaar_word_is_not_aadhaar(text):
    for detection in RuleDetector().detect(text):
        assert detection.identifier_type != "AADHAAR"


def test_twelve_identical_digits_with_aadhaar_word_is_aadhaar():
    [detection] = RuleDetector().detect("aadhaar 000000000000")
    assert detection.identifier_type == "AADHAAR"
    assert detection.end - detection.start == 12


def test_twelve_identical_devanagari_digits_without_word_is_not_aadhaar():
    for detection in RuleDetector().detect("ref ०००००००००००० only"):
        assert detection.identifier_type != "AADHAAR"
