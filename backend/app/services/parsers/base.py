import datetime as dt
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

KindHint = Literal["expense", "income", "refund", "internal_transfer"]


class StatementParseError(Exception):
    """Raised when an uploaded bank statement cannot be parsed or reconciled."""

    def __init__(self, message: str, code: str = "UNPARSEABLE_STATEMENT") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass(frozen=True)
class RawRow:
    """Bank-agnostic normalized transaction row produced by a StatementParser."""

    date: dt.date
    merchant: str
    signed_amount: Decimal
    raw_type: str
    kind_hint: KindHint | None = None


@dataclass(frozen=True)
class ParsedStatement:
    """Normalized, mathematically reconciled statement returned by a StatementParser."""

    bank_name: str
    account_holder: str | None
    currency: str | None
    rows: list[RawRow]


class StatementParser(ABC):
    """Pluggable bank statement parser contract."""

    parser_id: str
    bank_name: str

    @abstractmethod
    def can_parse(self, file_bytes: bytes, filename: str) -> bool:
        """Return True if this parser recognizes the file format and bank."""

    @abstractmethod
    def parse(self, file_bytes: bytes) -> ParsedStatement:
        """
        Parse and reconcile a statement into chronological RawRows (oldest -> newest).

        Raises StatementParseError on malformed structure or failed reconciliation.
        """
