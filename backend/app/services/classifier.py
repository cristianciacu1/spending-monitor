import re
import unicodedata
from decimal import Decimal
from typing import Literal

from app.services.parsers.base import RawRow

TransactionKind = Literal["expense", "income", "refund", "internal_transfer"]

_REFUND_KEYWORDS = (
    "refund",
    "reversal",
    "chargeback",
    "cashback",
    "storno",
    "rückerstattung",
    "ruckerstattung",
    "gutschrift",
)

_SELF_TRANSFER_PHRASES = (
    "internal transfer",
    "own account",
    "savings vault",
    "transfer to savings",
    "transfer from savings",
    "account transfer",
)


def _name_tokens(value: str) -> list[str]:
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9]+", ascii_only.lower())


def _matches_account_holder(merchant: str, account_holder: str | None) -> bool:
    if not account_holder:
        return False
    holder_tokens = _name_tokens(account_holder)
    merchant_tokens = _name_tokens(merchant)
    if len(holder_tokens) < 2 or not merchant_tokens:
        return False
    # Exact token-set match handles both "Jordan-Lee Meyer" and "MEYER, JORDAN-LEE"
    return set(holder_tokens) == set(merchant_tokens)


def classify_transaction(
    row: RawRow,
    account_holder: str | None = None,
) -> TransactionKind:
    """
    Bank-agnostic classifier separating expenses from excluded items
    (income, refund, internal_transfer).
    """
    if row.kind_hint is not None:
        return row.kind_hint

    if _matches_account_holder(row.merchant, account_holder):
        return "internal_transfer"

    combined_lower = f"{row.merchant} {row.raw_type}".lower()

    if any(phrase in combined_lower for phrase in _SELF_TRANSFER_PHRASES):
        return "internal_transfer"

    if row.signed_amount > Decimal("0.00"):
        if any(keyword in combined_lower for keyword in _REFUND_KEYWORDS):
            return "refund"
        return "income"

    return "expense"
