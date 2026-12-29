from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel


class IdentifierType(StrEnum):
    AADHAAR = "AADHAAR"
    PAN = "PAN"
    PHONE = "PHONE"
    UPI = "UPI"
    BANK_ACCOUNT = "BANK_ACCOUNT"
    IFSC = "IFSC"
    EMAIL = "EMAIL"


class Detection(BaseModel):
    identifier_type: IdentifierType
    start: int
    end: int


class Detector(Protocol):
    def detect(self, text: str) -> list[Detection]: ...
