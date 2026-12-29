import re
from dataclasses import dataclass

from app.detect.checksums import is_valid_aadhaar
from app.detect.types import Detection, IdentifierType

_AADHAAR = re.compile(r"\d{4}\s?\d{4}\s?\d{4}")
_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_IFSC = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
_PHONE = re.compile(r"\+91\s?\d{5}[-\s]?\d{5}")
_EMAIL_OR_UPI = re.compile(r"[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+")
_BANK_ACCOUNT = re.compile(r"\b\d{9,18}\b")

_AADHAAR_CONTEXT = re.compile(r"aadhaar|आधार", re.IGNORECASE)
_BANK_CONTEXT = re.compile(r"account|a/c|khata", re.IGNORECASE)
_CONTEXT_WINDOW = 20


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
        return [
            _Candidate(IdentifierType.PHONE, match.start(), match.end())
            for match in _PHONE.finditer(text)
        ]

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
            suffix = match.group().split("@", 1)[1]
            identifier = IdentifierType.EMAIL if "." in suffix else IdentifierType.UPI
            candidates.append(_Candidate(identifier, match.start(), match.end()))
        return candidates

    def _aadhaars(self, text: str) -> list[_Candidate]:
        candidates: list[_Candidate] = []
        for match in _AADHAAR.finditer(text):
            if is_valid_aadhaar(match.group()) or self._has_context(
                text, match.start(), match.end(), _AADHAAR_CONTEXT
            ):
                candidates.append(
                    _Candidate(IdentifierType.AADHAAR, match.start(), match.end())
                )
        return candidates

    def _bank_accounts(self, text: str) -> list[_Candidate]:
        candidates: list[_Candidate] = []
        for match in _BANK_ACCOUNT.finditer(text):
            if self._has_context(text, match.start(), match.end(), _BANK_CONTEXT):
                candidates.append(
                    _Candidate(IdentifierType.BANK_ACCOUNT, match.start(), match.end())
                )
        return candidates

    def _has_context(
        self, text: str, start: int, end: int, pattern: re.Pattern[str]
    ) -> bool:
        window_start = max(0, start - _CONTEXT_WINDOW)
        window_end = min(len(text), end + _CONTEXT_WINDOW)
        return pattern.search(text[window_start:window_end]) is not None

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
