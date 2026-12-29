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
