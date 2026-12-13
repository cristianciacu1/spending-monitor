import datetime as dt
from decimal import Decimal

import pytest

from app.services.parsers.base import (
    ParsedStatement,
    RawRow,
    StatementParseError,
    StatementParser,
)
from app.services.parsers.registry import resolve_parser
from app.services.parsers.ubs_pdf import UbsPdfParser
from tests.ubs_pdf_fixture import (
    UbsFixtureRow,
    build_blank_scanned_pdf,
    build_other_bank_pdf,
    build_ubs_statement_pdf,
)


def _sample_multipage_rows() -> list[UbsFixtureRow]:
    """Newest -> oldest UBS rows covering all real-world edge cases."""
    return [
        # Page 1
        UbsFixtureRow(
            trade_date="30.11.2026",
            booking_date="30.11.2026",
            description_lines=("Muster Immobilien AG Mietzins", "Apt 4B"),
            grey_subline="e-banking payment order",
            signed_amount=Decimal("-1450.00"),
            value_date="30.11.2026",
        ),
        UbsFixtureRow(
            trade_date="29.11.2026",
            booking_date="30.11.2026",
            description_lines=("STADTVERKEHR ZUERICH;", "Payment UBS TWINT"),
            grey_subline=None,
            signed_amount=Decimal("-52.00"),
            value_date="29.11.2026",
        ),
        UbsFixtureRow(
            trade_date="25.11.2026",
            booking_date="25.11.2026",
            description_lines=("ACME SWITZERLAND GMBH",),
            grey_subline="salary payment",
            signed_amount=Decimal("6500.00"),
            value_date="25.11.2026",
        ),
        UbsFixtureRow(
            trade_date="11.11.2026",
            booking_date="16.11.2026",
            description_lines=("ALPINE FITNESS STUDIO AG",),
            grey_subline="12345678-0 01/30; Refund debit card",
            signed_amount=Decimal("120.00"),
            value_date="11.11.2026",
        ),
        UbsFixtureRow(
            trade_date="10.11.2026",
            booking_date="12.11.2026",
            description_lines=("ALPINE FITNESS STUDIO AG",),
            grey_subline="12345678-0 01/30; Debit card payment",
            signed_amount=Decimal("-120.00"),
            value_date="10.11.2026",
        ),
        # Page 2
        UbsFixtureRow(
            trade_date="08.11.2026",
            booking_date="10.11.2026",
            description_lines=("Bergbahn Beispiel AG",),
            grey_subline="12345678-0 01/30; Debit card payment",
            signed_amount=Decimal("-18.50"),
            value_date="08.11.2026",
        ),
        UbsFixtureRow(
            trade_date="08.11.2026",
            booking_date="10.11.2026",
            description_lines=("Bergbahn Beispiel AG",),
            grey_subline="12345678-0 01/30; Debit card payment",
            signed_amount=Decimal("-18.50"),
            value_date="08.11.2026",
        ),
        UbsFixtureRow(
            trade_date="31.10.2026",
            booking_date="02.11.2026",
            description_lines=("Coop City Musterplatz",),
            grey_subline="12345678-0 01/30; Debit card payment",
            signed_amount=Decimal("-42.50"),
            value_date="31.10.2026",
        ),
        UbsFixtureRow(
            trade_date="30.10.2026",
            booking_date="30.10.2026",
            description_lines=(", SAM; Debit UBS TWINT",),
            grey_subline=None,
            signed_amount=Decimal("-35.00"),
            value_date="30.10.2026",
        ),
        UbsFixtureRow(
            trade_date="30.10.2026",
            booking_date="30.10.2026",
            description_lines=("Balance closing of service prices",),
            grey_subline=None,
            signed_amount=Decimal("0.00"),
            value_date="31.10.2026",
        ),
        UbsFixtureRow(
            trade_date="24.10.2026",
            booking_date="24.10.2026",
            description_lines=("Alex Example",),
            grey_subline="e-banking credit",
            signed_amount=Decimal("500.00"),
            value_date="24.10.2026",
        ),
        UbsFixtureRow(
            trade_date="20.10.2026",
            booking_date="21.10.2026",
            description_lines=("CITY TAXI APP",),
            grey_subline="Reversal UBS TWINT",
            signed_amount=Decimal("14.50"),
            value_date="20.10.2026",
        ),
    ]


# ---------------------------------------------------------------------------
# Registry & Interface Tests
# ---------------------------------------------------------------------------


def test_registry_rejects_non_pdf_bytes() -> None:
    with pytest.raises(StatementParseError) as exc_info:
        resolve_parser(b"Date,Merchant,Amount\n2026-11-01,Coop,-12.50\n", "statement.csv")
    assert exc_info.value.code == "INVALID_PDF"


def test_registry_rejects_scanned_pdf_without_text() -> None:
    scanned = build_blank_scanned_pdf()
    with pytest.raises(StatementParseError) as exc_info:
        resolve_parser(scanned, "scanned.pdf")
    assert exc_info.value.code == "SCANNED_PDF_NOT_SUPPORTED"


def test_registry_rejects_unsupported_bank_pdf() -> None:
    other = build_other_bank_pdf()
    with pytest.raises(StatementParseError) as exc_info:
        resolve_parser(other, "n26_statement.pdf")
    assert exc_info.value.code == "UNSUPPORTED_STATEMENT_FORMAT"


def test_registry_selects_ubs_parser() -> None:
    pdf_bytes = build_ubs_statement_pdf(_sample_multipage_rows(), rows_per_first_page=5)
    parser = resolve_parser(pdf_bytes, "ubs_nov.pdf")
    assert isinstance(parser, UbsPdfParser)
    assert parser.bank_name == "UBS Switzerland"


def test_registry_supports_pluggable_custom_parser() -> None:
    class MockBankParser(StatementParser):
        parser_id = "mock_bank"
        bank_name = "Mock Bank"

        def can_parse(self, file_bytes: bytes, filename: str) -> bool:
            return filename.startswith("mock_") and file_bytes.startswith(b"%PDF-")

        def parse(self, file_bytes: bytes) -> ParsedStatement:
            return ParsedStatement(
                bank_name=self.bank_name,
                account_holder="Test User",
                currency="EUR",
                rows=[
                    RawRow(
                        date=dt.date(2026, 11, 1),
                        merchant="Bakery",
                        signed_amount=Decimal("-4.50"),
                        raw_type="Card",
                    )
                ],
            )

    other = build_other_bank_pdf()
    selected = resolve_parser(
        other,
        "mock_statement.pdf",
        parsers=[UbsPdfParser(), MockBankParser()],
    )
    assert selected.bank_name == "Mock Bank"


# ---------------------------------------------------------------------------
# UbsPdfParser Parsing & Reconciliation Tests
# ---------------------------------------------------------------------------


def test_ubs_parser_extracts_multipage_statement_and_reconciles() -> None:
    pdf_bytes = build_ubs_statement_pdf(
        _sample_multipage_rows(),
        account_holder="Alex Example",
        currency="CHF",
        opening_balance=Decimal("100.00"),
        rows_per_first_page=5,
        rows_per_next_page=10,
    )
    parser = UbsPdfParser()
    statement = parser.parse(pdf_bytes)

    assert statement.bank_name == "UBS Switzerland"
    assert statement.account_holder == "Alex Example"
    assert statement.currency == "CHF"
    # 12 rows in PDF minus 1 zero-amount "Balance closing of service prices" row = 11 rows
    assert len(statement.rows) == 11

    # Chronological order: oldest -> newest
    assert statement.rows[0].date == dt.date(2026, 10, 20)
    assert statement.rows[0].merchant == "CITY TAXI APP"
    assert statement.rows[0].signed_amount == Decimal("14.50")
    assert statement.rows[0].kind_hint == "refund"

    # Leading-comma inline TWINT cleaned
    sam_row = next(r for r in statement.rows if r.merchant == "SAM")
    assert sam_row.raw_type == "Debit UBS TWINT"
    assert sam_row.signed_amount == Decimal("-35.00")

    # Month-boundary purchase uses Trade date (31.10.2026), NOT Booking date (02.11.2026)
    coop_row = next(r for r in statement.rows if "Coop City" in r.merchant)
    assert coop_row.date == dt.date(2026, 10, 31)
    assert coop_row.raw_type == "Debit card payment"

    # Identical same-day charges both preserved
    bergbahn_rows = [r for r in statement.rows if r.merchant == "Bergbahn Beispiel AG"]
    assert len(bergbahn_rows) == 2
    assert all(r.signed_amount == Decimal("-18.50") for r in bergbahn_rows)

    # Salary payment gets kind_hint="income"
    salary_row = next(r for r in statement.rows if r.merchant == "ACME SWITZERLAND GMBH")
    assert salary_row.kind_hint == "income"
    assert salary_row.signed_amount == Decimal("6500.00")

    # Refund debit card gets kind_hint="refund"
    refund_row = next(
        r
        for r in statement.rows
        if r.merchant == "ALPINE FITNESS STUDIO AG" and r.signed_amount > 0
    )
    assert refund_row.kind_hint == "refund"
    assert refund_row.raw_type == "Refund debit card"

    # Wrapped inline TWINT split properly
    transit_row = next(r for r in statement.rows if r.merchant == "STADTVERKEHR ZUERICH")
    assert transit_row.raw_type == "Payment UBS TWINT"
    assert transit_row.signed_amount == Decimal("-52.00")

    # Wrapped dark merchant with grey subline joined properly
    rent_row = statement.rows[-1]
    assert rent_row.date == dt.date(2026, 11, 30)
    assert rent_row.merchant == "Muster Immobilien AG Mietzins Apt 4B"
    assert rent_row.raw_type == "e-banking payment order"
    assert rent_row.signed_amount == Decimal("-1450.00")


def test_ubs_parser_fails_on_running_balance_mismatch() -> None:
    rows = _sample_multipage_rows()[:3]
    # Corrupt the middle row's balance
    corrupted = [
        rows[0],
        UbsFixtureRow(
            trade_date=rows[1].trade_date,
            booking_date=rows[1].booking_date,
            description_lines=rows[1].description_lines,
            grey_subline=rows[1].grey_subline,
            signed_amount=rows[1].signed_amount,
            value_date=rows[1].value_date,
            balance=Decimal("9999.99"),
        ),
        rows[2],
    ]
    pdf_bytes = build_ubs_statement_pdf(corrupted, opening_balance=Decimal("0.00"))
    with pytest.raises(StatementParseError) as exc_info:
        UbsPdfParser().parse(pdf_bytes)
    assert exc_info.value.code == "RECONCILIATION_FAILED"


def test_ubs_parser_fails_on_transaction_count_mismatch() -> None:
    pdf_bytes = build_ubs_statement_pdf(
        _sample_multipage_rows()[:3],
        override_tx_count=99,
    )
    with pytest.raises(StatementParseError) as exc_info:
        UbsPdfParser().parse(pdf_bytes)
    assert exc_info.value.code == "RECONCILIATION_FAILED"


def test_ubs_parser_fails_on_turnover_total_mismatch() -> None:
    pdf_bytes = build_ubs_statement_pdf(
        _sample_multipage_rows()[:3],
        override_total_debit=Decimal("-1.00"),
    )
    with pytest.raises(StatementParseError) as exc_info:
        UbsPdfParser().parse(pdf_bytes)
    assert exc_info.value.code == "RECONCILIATION_FAILED"


def test_ubs_parser_fails_when_turnover_footer_missing() -> None:
    pdf_bytes = build_ubs_statement_pdf(
        _sample_multipage_rows()[:3],
        include_turnover=False,
    )
    with pytest.raises(StatementParseError) as exc_info:
        UbsPdfParser().parse(pdf_bytes)
    assert exc_info.value.code == "RECONCILIATION_FAILED"


def test_ubs_parser_handles_missing_row_dividers_with_anchor_subsplitting() -> None:
    pdf_bytes = build_ubs_statement_pdf(
        _sample_multipage_rows(),
        account_holder="Alex Example",
        currency="CHF",
        opening_balance=Decimal("100.00"),
        rows_per_first_page=5,
        rows_per_next_page=10,
        include_row_dividers=False,
    )
    statement = UbsPdfParser().parse(pdf_bytes)
    assert len(statement.rows) == 11
    assert statement.rows[0].date == dt.date(2026, 10, 20)
    assert statement.rows[-1].date == dt.date(2026, 11, 30)


def test_ubs_parser_handles_narrow_tj_word_spacing_without_space_glyphs() -> None:
    pdf_bytes = build_ubs_statement_pdf(
        _sample_multipage_rows(),
        account_holder="Alex Example",
        currency="CHF",
        opening_balance=Decimal("100.00"),
        rows_per_first_page=5,
        rows_per_next_page=10,
        narrow_positioned_spaces=True,
    )
    statement = UbsPdfParser().parse(pdf_bytes)
    assert len(statement.rows) == 11
    rent_row = statement.rows[-1]
    assert rent_row.merchant == "Muster Immobilien AG Mietzins Apt 4B"
    assert rent_row.raw_type == "e-banking payment order"
    salary_row = next(r for r in statement.rows if r.merchant == "ACME SWITZERLAND GMBH")
    assert salary_row.kind_hint == "income"
