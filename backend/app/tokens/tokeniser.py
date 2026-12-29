import re

from pydantic import BaseModel, field_serializer

from app.detect.types import Detection, IdentifierType

_IDENTIFIER_NAMES = "|".join(t.name for t in IdentifierType)
_TOKEN_PATTERN = re.compile(rf"<\s*(?:{_IDENTIFIER_NAMES})_\d+\s*>", re.IGNORECASE)
_CANONICAL_TOKEN_PATTERN = re.compile(rf"<(?:{_IDENTIFIER_NAMES})_\d+>")


class TokenReservedError(RuntimeError):
    pass


class TokenMapping(BaseModel):
    token: str
    identifier_type: IdentifierType
    value: str

    @field_serializer("value")
    def _redact_value(self, _value: str) -> str:
        return "<redacted>"

    def __repr_args__(self):
        return [
            ("token", self.token),
            ("identifier_type", self.identifier_type),
            ("value", "<redacted>"),
        ]

    def __repr__(self) -> str:
        return (
            f"TokenMapping(token={self.token!r}, "
            f"identifier_type={self.identifier_type!r}, value=<redacted>)"
        )

    def __str__(self) -> str:
        return self.__repr__()


class RestoreResult(BaseModel):
    text: str
    unknown_tokens: list[str]


def _parse_number(token: str, identifier_type: IdentifierType) -> int | None:
    match = re.fullmatch(rf"<{identifier_type.name}_(\d+)>", token)
    return int(match.group(1)) if match else None


class TokenSession:
    def __init__(self, existing: list[TokenMapping]) -> None:
        self._existing_by_pair: dict[tuple[IdentifierType, str], str] = {}
        self._issued_by_pair: dict[tuple[IdentifierType, str], str] = {}
        self._taken: dict[IdentifierType, set[int]] = {t: set() for t in IdentifierType}
        self.new_mappings: list[TokenMapping] = []
        for mapping in existing:
            self._existing_by_pair[(mapping.identifier_type, mapping.value)] = mapping.token
            number = _parse_number(mapping.token, mapping.identifier_type)
            if number is not None:
                self._taken[mapping.identifier_type].add(number)

    def _absorb_reserved(self, reserved: set[str]) -> None:
        for token in reserved:
            # a lowercase or reshaped token is a reshape, not a collision:
            # it never consumes a number, only flags as unknown at restore time.
            if not _CANONICAL_TOKEN_PATTERN.fullmatch(token):
                continue
            for identifier_type in IdentifierType:
                number = _parse_number(token, identifier_type)
                if number is not None:
                    self._taken[identifier_type].add(number)
                    break

    def token_for(self, identifier_type: IdentifierType, value: str) -> str:
        pair = (identifier_type, value)
        existing = self._existing_by_pair.get(pair)
        if existing is not None:
            return existing
        issued = self._issued_by_pair.get(pair)
        if issued is not None:
            return issued
        taken = self._taken[identifier_type]
        next_number = max(taken, default=0) + 1
        token = f"<{identifier_type.name}_{next_number}>"
        taken.add(next_number)
        self._issued_by_pair[pair] = token
        self.new_mappings.append(
            TokenMapping(token=token, identifier_type=identifier_type, value=value)
        )
        return token


def tokenise(
    text: str,
    detections: list[Detection],
    session: TokenSession,
    reserved: set[str],
) -> str:
    session._absorb_reserved(reserved)
    ordered = sorted(detections, key=lambda d: d.start)
    minted: list[tuple[Detection, str]] = []
    for detection in ordered:
        value = text[detection.start : detection.end]
        token = session.token_for(detection.identifier_type, value)
        if token in reserved:
            raise TokenReservedError("reserved token collision")
        minted.append((detection, token))
    rebuilt = text
    for detection, token in reversed(minted):
        rebuilt = rebuilt[: detection.start] + token + rebuilt[detection.end :]
    return rebuilt


def find_tokens(text: str) -> set[str]:
    return set(_TOKEN_PATTERN.findall(text))


def restore(
    text: str,
    mappings: list[TokenMapping],
    reserved: set[str],
) -> RestoreResult:
    token_to_value = {mapping.token: mapping.value for mapping in mappings}
    unknown: list[str] = []
    seen: set[str] = set()

    def replace(match: re.Match[str]) -> str:
        matched = match.group(0)
        if matched in reserved:
            if matched not in seen:
                seen.add(matched)
                unknown.append(matched)
            return matched
        if matched in token_to_value:
            return token_to_value[matched]
        if matched not in seen:
            seen.add(matched)
            unknown.append(matched)
        return matched

    restored = _TOKEN_PATTERN.sub(replace, text)
    return RestoreResult(text=restored, unknown_tokens=unknown)
