import datetime as dt
from decimal import Decimal

import pytest

from app.services.parsers.base import StatementParseError
from app.services.parsers.registry import resolve_parser
from app.services.parsers.ubs_credit_card_pdf import UbsCreditCardPdfParser
from tests.ubs_pdf_fixture import (
    UbsCcFixtureRow,
    UbsFixtureRow,
    build_ubs_credit_card_pdf,
    build_ubs_statement_pdf,
)


def _sample_cc_rows() -> list[UbsCcFixtureRow]:
    """Chronological UBS credit card rows covering all real-world edge cases."""
    return [
        # Page 2
        UbsCcFixtureRow(
            booking_date="13.11.2026",
            merchant="Migros Markt Musterplatz",
            mcc_label="Grocery stores",
            tx_date="12.11.2026",
            amount=Decimal("12.40"),
        ),
        UbsCcFixtureRow(
            booking_date="15.11.2026",
            merchant="CAFE BEISPIEL ZUERICH",
            mcc_label="Restaurants, Bars",
            tx_date="14.11.2026",
            amount=Decimal("34.50"),
        ),
        UbsCcFixtureRow(
            booking_date="25.11.2026",
            merchant="Grand Example Hotel London GB",
            mcc_label="Hotels",
            tx_date="21.11.2026",
            amount=Decimal("210.00"),
            fx_currency="GBP",
            fx_amount=Decimal("190.00"),
            extra_lines=(
                "Exchange rate 1.1052631579 of 22.11.2026",
                "1.75% processing fee",
                "Check-in-date: 20.11.26",
                "No. of nights: 2",
            ),
        ),
        UbsCcFixtureRow(
            booking_date="25.11.2026",
            merchant="1.75% CHF surcharge abroad",
            mcc_label=None,
            tx_date="22.11.2026",
            amount=Decimal("3.68"),
        ),
        # Page 3 (continuation with carry-forward, duplicate same-day tickets & refund credit)
        UbsCcFixtureRow(
            booking_date="06.12.2026",
            merchant="SBB CFF FFS Online Ticket",
            mcc_label="Transportation Services n.e.c.",
            tx_date="04.12.2026",
            amount=Decimal("15.00"),
        ),
        UbsCcFixtureRow(
            booking_date="06.12.2026",
            merchant="SBB CFF FFS Online Ticket",
            mcc_label="Transportation Services n.e.c.",
            tx_date="04.12.2026",
            amount=Decimal("15.00"),
        ),
        UbsCcFixtureRow(
            booking_date="07.12.2026",
            merchant="EXAMPLE DEPT STORE LONDON GB",
            mcc_label="Department stores",
            tx_date="05.12.2026",
            amount=Decimal("-40.00"),
        ),
        UbsCcFixtureRow(
            booking_date="08.12.2026",
            merchant="PAPER & OFFICE SUPPLIES AG",
            mcc_label="Office supply stores",
            tx_date="06.12.2026",
            amount=Decimal("11.50"),
        ),
    ]


# ---------------------------------------------------------------------------
# Parser & Registry Unit Tests
# ---------------------------------------------------------------------------


def test_registry_routes_by_statement_type_and_detects_mismatches() -> None:
    cc_pdf = build_ubs_credit_card_pdf(_sample_cc_rows(), rows_per_detail_page=4)
    bank_pdf = build_ubs_statement_pdf(
        [
            UbsFixtureRow(
                trade_date="30.11.2026",
                booking_date="30.11.2026",
                description_lines=("Swisscom (Schweiz) AG",),
                grey_subline="e-banking payment order",
                signed_amount=Decimal("-29.00"),
                value_date="30.11.2026",
            )
        ]
    )

    # Explicit statementType selects exact parser
    cc_parser = resolve_parser(
        cc_pdf, "cc.pdf", statement_type="ubs_credit_card_statement"
    )
    assert isinstance(cc_parser, UbsCreditCardPdfParser)

    # Auto-detect also resolves credit card parser when statementType is omitted
    auto_parser = resolve_parser(cc_pdf, "cc.pdf")
    assert isinstance(auto_parser, UbsCreditCardPdfParser)

    # Mismatched statementType gives clear STATEMENT_TYPE_MISMATCH hint
    with pytest.raises(StatementParseError) as mismatch_exc:
        resolve_parser(cc_pdf, "cc.pdf", statement_type="ubs_bank_statement")
    assert mismatch_exc.value.code == "STATEMENT_TYPE_MISMATCH"
    assert "Credit Card" in mismatch_exc.value.message

    with pytest.raises(StatementParseError) as reverse_mismatch:
        resolve_parser(bank_pdf, "bank.pdf", statement_type="ubs_credit_card_statement")
    assert reverse_mismatch.value.code == "STATEMENT_TYPE_MISMATCH"

    # Unknown statementType returns UNSUPPORTED_STATEMENT_TYPE
    with pytest.raises(StatementParseError) as unknown_exc:
        resolve_parser(cc_pdf, "cc.pdf", statement_type="unknown_bank")
    assert unknown_exc.value.code == "UNSUPPORTED_STATEMENT_TYPE"


def test_ubs_cc_parser_extracts_multipage_statement_with_fx_and_narrow_spaces() -> None:
    pdf_bytes = build_ubs_credit_card_pdf(
        _sample_cc_rows(),
        account_holder="JORDAN MEYER",
        currency="CHF",
        rows_per_detail_page=4,
        narrow_positioned_spaces=True,
    )
    parser = UbsCreditCardPdfParser()
    statement = parser.parse(pdf_bytes)

    assert statement.bank_name == "UBS Switzerland (Credit Card)"
    assert statement.account_holder == "JORDAN MEYER"
    assert statement.currency == "CHF"
    assert len(statement.rows) == 8

    # First row uses purchase date (12.11.2026), NOT booking date (13.11.2026)
    first = statement.rows[0]
    assert first.date == dt.date(2026, 11, 12)
    assert first.merchant == "Migros Markt Musterplatz"
    assert first.signed_amount == Decimal("-12.40")
    assert "Grocery stores" in first.raw_type
    assert first.kind_hint is None

    # Foreign currency hotel charge uses billed CHF amount (210.00), NOT GBP 190.00
    hotel = next(r for r in statement.rows if "Grand Example Hotel" in r.merchant)
    assert hotel.date == dt.date(2026, 11, 21)
    assert hotel.merchant == "Grand Example Hotel London GB"
    assert hotel.signed_amount == Decimal("-210.00")
    assert "Hotels" in hotel.raw_type

    # Surcharge row with no MCC line parses cleanly
    surcharge = next(r for r in statement.rows if "surcharge abroad" in r.merchant)
    assert surcharge.date == dt.date(2026, 11, 22)
    assert surcharge.signed_amount == Decimal("-3.68")

    # Identical same-day SBB tickets both preserved
    sbb_rows = [r for r in statement.rows if "SBB CFF FFS" in r.merchant]
    assert len(sbb_rows) == 2
    assert all(r.date == dt.date(2026, 12, 4) for r in sbb_rows)
    assert all(r.signed_amount == Decimal("-15.00") for r in sbb_rows)

    # Negative card amount becomes positive refund inflow with kind_hint="refund"
    refund = next(r for r in statement.rows if "EXAMPLE DEPT STORE" in r.merchant)
    assert refund.date == dt.date(2026, 12, 5)
    assert refund.signed_amount == Decimal("40.00")
    assert refund.kind_hint == "refund"


def test_ubs_cc_parser_reconciliation_failures() -> None:
    # 1. Corrupted carry-forward amount
    bad_carry = build_ubs_credit_card_pdf(
        _sample_cc_rows(),
        rows_per_detail_page=4,
        override_carry_forward_to=Decimal("999.99"),
    )
    with pytest.raises(StatementParseError) as exc1:
        UbsCreditCardPdfParser().parse(bad_carry)
    assert exc1.value.code == "RECONCILIATION_FAILED"

    # 2. Corrupted Card total on detail page
    bad_total = build_ubs_credit_card_pdf(
        _sample_cc_rows(),
        rows_per_detail_page=4,
        override_card_total=Decimal("500.00"),
    )
    with pytest.raises(StatementParseError) as exc2:
        UbsCreditCardPdfParser().parse(bad_total)
    assert exc2.value.code == "RECONCILIATION_FAILED"

    # 3. Page 1 billing summary disagrees with Detail statement Card total
    bad_p1 = build_ubs_credit_card_pdf(
        _sample_cc_rows(),
        rows_per_detail_page=4,
        override_page1_card_total=Decimal("100.00"),
    )
    with pytest.raises(StatementParseError) as exc3:
        UbsCreditCardPdfParser().parse(bad_p1)
    assert exc3.value.code == "RECONCILIATION_FAILED"
