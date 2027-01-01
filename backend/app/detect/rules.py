import re
from dataclasses import dataclass

from app.detect.checksums import is_valid_aadhaar
from app.detect.types import Detection, IdentifierType

_DIGIT = r"0-9\u0966-\u096F"
_DIGIT_6_9 = r"6-9\u096C-\u096F"
_SEP = r"[\s\-]*"

_AADHAAR = re.compile(rf"[{_DIGIT}](?:{_SEP}[{_DIGIT}]){{11}}")
_PHONE = re.compile(
    rf"(?:(?:\+?(?:91|९१)|0|०){_SEP})?[{_DIGIT_6_9}](?:{_SEP}[{_DIGIT}]){{9}}"
)
_PAN = re.compile(r"\b[A-Za-z]{5}[0-9]{4}[A-Za-z]\b")
_IFSC = re.compile(r"\b[A-Za-z]{4}0[A-Za-z0-9]{6}\b")
_EMAIL_OR_UPI = re.compile(r"[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+")
_BANK_ACCOUNT = re.compile(r"\b\d{9,18}\b")

_AADHAAR_CONTEXT = re.compile(r"aadhaar|आधार", re.IGNORECASE)
_BANK_CONTEXT_WORDS = ("account", "a/c", "khata", "खाता", "खाते", "खातों")
_AADHAAR_WINDOW = 20
_BANK_WINDOW = 40
_EMAIL_TRAILING_STRIP = ".,;!?)]\"'"


@dataclass(frozen=True)
class _Candidate:
    identifier_type: IdentifierType
    start: int
    end: int


class RuleDetector:
    def detect(self, text: str) -> list[Detection]:
        candidates: list[_Candidate] = []
        candidates.extend(self._phones(text))
        candidates.extend(self._pans(text))
        candidates.extend(self._ifscs(text))
        candidates.extend(self._emails_or_upis(text))
        candidates.extend(self._aadhaars(text))
        candidates.extend(self._bank_accounts(text))
        chosen = self._resolve_overlaps(candidates)
        return [
            Detection(
                identifier_type=candidate.identifier_type,
                start=candidate.start,
                end=candidate.end,
            )
            for candidate in sorted(chosen, key=lambda candidate: candidate.start)
        ]

    def _phones(self, text: str) -> list[_Candidate]:
        candidates: list[_Candidate] = []
        for match in _PHONE.finditer(text):
            if self._borders_digit(text, match.start(), match.end()):
                continue
            candidates.append(_Candidate(IdentifierType.PHONE, match.start(), match.end()))
        return candidates

    def _pans(self, text: str) -> list[_Candidate]:
        return [
            _Candidate(IdentifierType.PAN, match.start(), match.end())
            for match in _PAN.finditer(text)
        ]

    def _ifscs(self, text: str) -> list[_Candidate]:
        return [
            _Candidate(IdentifierType.IFSC, match.start(), match.end())
            for match in _IFSC.finditer(text)
        ]

    def _emails_or_upis(self, text: str) -> list[_Candidate]:
        candidates: list[_Candidate] = []
        for match in _EMAIL_OR_UPI.finditer(text):
            end = match.end()
            while end > match.start() and text[end - 1] in _EMAIL_TRAILING_STRIP:
                end -= 1
            suffix = text[match.start():end].split("@", 1)[1]
            if "." in suffix:
                identifier = IdentifierType.EMAIL
            else:
                if not suffix or not suffix[0].isalpha():
                    continue
                identifier = IdentifierType.UPI
            candidates.append(_Candidate(identifier, match.start(), end))
        return candidates

    def _aadhaars(self, text: str) -> list[_Candidate]:
        candidates: list[_Candidate] = []
        for match in _AADHAAR.finditer(text):
            if self._borders_digit(text, match.start(), match.end()):
                continue
            has_context = self._has_aadhaar_context(text, match.start(), match.end())
            if has_context:
                candidates.append(
                    _Candidate(IdentifierType.AADHAAR, match.start(), match.end())
                )
                continue
            digits_only = "".join(ch for ch in match.group() if ch.isdecimal())
            if len(set(digits_only)) == 1:
                continue
            if is_valid_aadhaar(match.group()):
                candidates.append(
                    _Candidate(IdentifierType.AADHAAR, match.start(), match.end())
                )
        return candidates

    def _bank_accounts(self, text: str) -> list[_Candidate]:
        candidates: list[_Candidate] = []
        for match in _BANK_ACCOUNT.finditer(text):
            if self._has_bank_context(text, match.start()):
                candidates.append(
                    _Candidate(IdentifierType.BANK_ACCOUNT, match.start(), match.end())
                )
        return candidates

    def _borders_digit(self, text: str, start: int, end: int) -> bool:
        before = text[start - 1:start] if start > 0 else ""
        after = text[end:end + 1]
        return before.isdecimal() or after.isdecimal()

    def _has_aadhaar_context(self, text: str, start: int, end: int) -> bool:
        window_start = max(0, start - _AADHAAR_WINDOW)
        window_end = min(len(text), end + _AADHAAR_WINDOW)
        return _AADHAAR_CONTEXT.search(text[window_start:window_end]) is not None

    def _has_bank_context(self, text: str, start: int) -> bool:
        window = text[max(0, start - _BANK_WINDOW):start].lower()
        return any(word in window for word in _BANK_CONTEXT_WORDS)

    def _resolve_overlaps(self, candidates: list[_Candidate]) -> list[_Candidate]:
        ordered = sorted(
            candidates,
            key=lambda candidate: (-(candidate.end - candidate.start), candidate.start),
        )
        kept: list[_Candidate] = []
        for candidate in ordered:
            overlaps = any(
                candidate.start < existing.end and existing.start < candidate.end
                for existing in kept
            )
            if not overlaps:
                kept.append(candidate)
        return kept
