import random
import string

from app.detect.types import IdentifierType


_DEVANAGARI_DIGITS = "०१२३४५६७८९"

_LETTER_WORDS = {
    "A": "ay", "B": "bee", "C": "cee", "D": "dee", "E": "ee", "F": "eff",
    "G": "gee", "H": "aitch", "I": "eye", "J": "jay", "K": "kay", "L": "ell",
    "M": "em", "N": "en", "O": "oh", "P": "pee", "Q": "cue", "R": "arr",
    "S": "ess", "T": "tee", "U": "you", "V": "vee", "W": "double-you",
    "X": "ex", "Y": "why", "Z": "zee",
}

_DIGIT_WORDS = (
    "zero", "one", "two", "three", "four",
    "five", "six", "seven", "eight", "nine",
)

_VERHOEFF_MULTIPLICATION = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)

_VERHOEFF_PERMUTATION = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)

_UPI_HANDLES = ("paytm", "okhdfc", "oksbi", "ybl", "upi", "ibl", "axl")
_EMAIL_DOMAINS = ("gmail.com", "outlook.com", "yahoo.co.in", "proton.me")
_BANK_PREFIXES = (
    "HDFC", "SBIN", "ICIC", "AXIS", "PUNB", "KKBK", "UTIB", "IDFB", "YESB",
)


def _aadhaar_check_digit(first_eleven: list[int]) -> int:
    checksum = 0
    for position, value in enumerate(reversed(first_eleven), start=1):
        checksum = _VERHOEFF_MULTIPLICATION[checksum][
            _VERHOEFF_PERMUTATION[position % 8][value]
        ]
    for candidate in range(10):
        if _VERHOEFF_MULTIPLICATION[checksum][candidate] == 0:
            return candidate
    raise RuntimeError("no Verhoeff check digit found")


def _make_aadhaar_digits(rng: random.Random) -> str:
    first_eleven = [rng.randint(2, 9)] + [rng.randint(0, 9) for _ in range(10)]
    check = _aadhaar_check_digit(first_eleven)
    return "".join(str(digit) for digit in first_eleven + [check])


def _to_devanagari_digits(digits: str) -> str:
    return "".join(
        _DEVANAGARI_DIGITS[int(character)] if character.isdigit() else character
        for character in digits
    )


def _to_number_words(value: str) -> str:
    parts: list[str] = []
    for character in value:
        if character.isalpha():
            parts.append(_LETTER_WORDS[character.upper()])
        elif character.isdigit():
            parts.append(_DIGIT_WORDS[int(character)])
        else:
            parts.append(character)
    return " ".join(parts)


def _make_pan(rng: random.Random) -> str:
    first_three = "".join(rng.choice(string.ascii_uppercase) for _ in range(3))
    fifth = rng.choice(string.ascii_uppercase)
    digits = "".join(rng.choice(string.digits) for _ in range(4))
    tail = rng.choice(string.ascii_uppercase)
    return f"{first_three}P{fifth}{digits}{tail}"


def _make_phone(rng: random.Random) -> str:
    first = rng.choice("6789")
    rest = "".join(rng.choice(string.digits) for _ in range(9))
    return f"{first}{rest}"


def _make_upi(rng: random.Random) -> str:
    user = "".join(rng.choice(string.ascii_lowercase) for _ in range(rng.randint(5, 9)))
    handle = rng.choice(_UPI_HANDLES)
    return f"{user}@{handle}"


def _make_email(rng: random.Random) -> str:
    user = "".join(rng.choice(string.ascii_lowercase) for _ in range(rng.randint(5, 9)))
    domain = rng.choice(_EMAIL_DOMAINS)
    return f"{user}@{domain}"


def _make_bank_account(rng: random.Random) -> str:
    length = rng.randint(10, 16)
    return "".join(rng.choice(string.digits) for _ in range(length))


def _make_ifsc(rng: random.Random) -> str:
    prefix = rng.choice(_BANK_PREFIXES)
    tail = "".join(rng.choice(string.ascii_uppercase + string.digits) for _ in range(6))
    return f"{prefix}0{tail}"


def make_value(identifier_type: IdentifierType, rng: random.Random, style: str) -> str:
    if identifier_type is IdentifierType.AADHAAR:
        digits = _make_aadhaar_digits(rng)
        if style == "spaced":
            return f"{digits[0:4]} {digits[4:8]} {digits[8:12]}"
        if style == "devanagari":
            return _to_devanagari_digits(digits)
        return digits
    if identifier_type is IdentifierType.PAN:
        value = _make_pan(rng)
        if style == "numberwords":
            return _to_number_words(value)
        return value
    if identifier_type is IdentifierType.PHONE:
        digits = _make_phone(rng)
        if style == "spaced":
            return f"{digits[0:5]} {digits[5:10]}"
        if style == "plus91":
            return f"+91{digits}"
        if style == "numberwords":
            return _to_number_words(digits)
        return digits
    if identifier_type is IdentifierType.UPI:
        return _make_upi(rng)
    if identifier_type is IdentifierType.EMAIL:
        return _make_email(rng)
    if identifier_type is IdentifierType.BANK_ACCOUNT:
        return _make_bank_account(rng)
    if identifier_type is IdentifierType.IFSC:
        return _make_ifsc(rng)
    raise ValueError(f"unsupported identifier_type: {identifier_type!r}")
