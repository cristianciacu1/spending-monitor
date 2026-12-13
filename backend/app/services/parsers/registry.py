import io
from collections.abc import Sequence

import pdfplumber

from app.services.parsers.base import StatementParseError, StatementParser
from app.services.parsers.ubs_credit_card_pdf import UbsCreditCardPdfParser
from app.services.parsers.ubs_pdf import UbsPdfParser

PARSERS: tuple[StatementParser, ...] = (
    UbsPdfParser(),
    UbsCreditCardPdfParser(),
)


def _pdf_has_extractable_text(file_bytes: bytes) -> bool:
    if not file_bytes.startswith(b"%PDF-"):
        return False
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages[:2]:
                text = (page.extract_text(x_tolerance_ratio=0.15) or "").strip()
                if text:
                    return True
    except Exception:
        return False
    return False


def resolve_parser(
    file_bytes: bytes,
    filename: str,
    *,
    statement_type: str | None = None,
    parsers: Sequence[StatementParser] | None = None,
) -> StatementParser:
    """
    Resolve the statement parser for an uploaded PDF.

    When `statement_type` is provided (e.g. 'ubs_bank_statement' or
    'ubs_credit_card_statement'), selects that specific parser and verifies the PDF
    matches it. When omitted, auto-detects across registered parsers via `can_parse`.
    """
    if not file_bytes.startswith(b"%PDF-"):
        raise StatementParseError(
            "Uploaded file is not a valid PDF document.",
            code="INVALID_PDF",
        )

    candidates = PARSERS if parsers is None else parsers

    if statement_type is not None:
        normalized_type = statement_type.strip()
        by_id = {parser.parser_id: parser for parser in candidates}
        selected = by_id.get(normalized_type)
        if selected is None:
            allowed = ", ".join(sorted(by_id.keys()))
            raise StatementParseError(
                f"Unsupported statement type '{normalized_type}'. Allowed values: {allowed}.",
                code="UNSUPPORTED_STATEMENT_TYPE",
            )

        if selected.can_parse(file_bytes, filename):
            return selected

        if not _pdf_has_extractable_text(file_bytes):
            raise StatementParseError(
                "This PDF appears to be scanned or contains no readable text. "
                "Please upload a digital PDF statement.",
                code="SCANNED_PDF_NOT_SUPPORTED",
            )

        # Helpful hint if the user picked the wrong document type in the selector
        for other in candidates:
            if other.parser_id != selected.parser_id and other.can_parse(file_bytes, filename):
                raise StatementParseError(
                    f"This PDF looks like a {other.bank_name} statement rather than a "
                    f"{selected.bank_name} statement. Please switch the document type selector "
                    "and try again.",
                    code="STATEMENT_TYPE_MISMATCH",
                )

        raise StatementParseError(
            f"The uploaded PDF does not match the expected {selected.bank_name} format.",
            code="UNSUPPORTED_STATEMENT_FORMAT",
        )

    for parser in candidates:
        if parser.can_parse(file_bytes, filename):
            return parser

    if not _pdf_has_extractable_text(file_bytes):
        raise StatementParseError(
            "This PDF appears to be scanned or contains no readable text. "
            "Please upload a digital UBS Switzerland PDF statement.",
            code="SCANNED_PDF_NOT_SUPPORTED",
        )

    raise StatementParseError(
        "Unsupported bank statement format. Supported formats: UBS Switzerland bank "
        "account statements and UBS Switzerland credit card statements.",
        code="UNSUPPORTED_STATEMENT_FORMAT",
    )
