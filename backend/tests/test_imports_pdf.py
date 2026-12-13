import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser
from app.config import Settings
from app.models import Category, MonthlyBudget, Transaction
from app.routers.imports import get_llm_client
from app.services.categorizer import ExpenseToCategorize
from tests.ubs_pdf_fixture import (
    UbsCcFixtureRow,
    UbsFixtureRow,
    build_blank_scanned_pdf,
    build_other_bank_pdf,
    build_ubs_credit_card_pdf,
    build_ubs_statement_pdf,
)


class _RecordingMockLlmClient:
    """Deterministic mock LLM client for testing categorization & batching."""

    def __init__(
        self,
        category_by_substring: dict[str, str] | None = None,
        *,
        fail: bool = False,
        return_invalid_for: set[str] | None = None,
    ) -> None:
        self.category_by_substring = category_by_substring or {}
        self.fail = fail
        self.return_invalid_for = return_invalid_for or set()
        self.seen_merchants: list[str] = []

    def categorize_batch(
        self,
        expenses: Sequence[ExpenseToCategorize],
        categories: Sequence[Category],  # noqa: ARG002
        currency: str,  # noqa: ARG002
        location_context: str,  # noqa: ARG002
    ) -> list[dict[str, Any]]:
        self.seen_merchants.extend(item.row.merchant for item in expenses)
        if self.fail:
            raise RuntimeError("Simulated LLM outage")

        out: list[dict[str, Any]] = []
        for item in expenses:
            merchant = item.row.merchant
            if merchant in self.return_invalid_for:
                out.append(
                    {
                        "txIndex": item.tx_index,
                        "categoryId": "nonexistent-category-id",
                        "aiReasoning": "Hallucinated category",
                        "shortReasoning": "Invalid",
                    }
                )
                continue

            matched = "shopping"
            for sub, cat_id in self.category_by_substring.items():
                if sub.lower() in merchant.lower():
                    matched = cat_id
                    break
            out.append(
                {
                    "txIndex": item.tx_index,
                    "categoryId": matched,
                    "aiReasoning": f"Mock AI matched '{merchant}' to {matched}.",
                    "shortReasoning": f"Matched {matched}",
                }
            )
        return out


def _pipeline_rows() -> list[UbsFixtureRow]:
    """
    11 rows (newest -> oldest) including:
    - 1 zero-amount service-closing row (dropped after reconciliation)
    - 5 expenses:
      - Rent (Nov)
      - ZVV TWINT (Nov)
      - 2 identical same-day Bergbahn Beispiel AG charges (Nov)
      - Coop purchase with Oct 31 trade date / Nov 2 booking date (lands in Oct!)
    - 5 excluded items:
      - Salary payment (income)
      - Debit card refund (refund)
      - TWINT reversal (refund)
      - Account holder self-transfer outflow & inflow (internal_transfer)
    """
    return [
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
            description_lines=("ZVV Transport;", "Payment UBS TWINT"),
            grey_subline=None,
            signed_amount=Decimal("-60.00"),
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
            trade_date="08.11.2026",
            booking_date="10.11.2026",
            description_lines=("Bergbahn Beispiel AG",),
            grey_subline="12345678-0 01/30; Debit card payment",
            signed_amount=Decimal("-20.00"),
            value_date="08.11.2026",
        ),
        UbsFixtureRow(
            trade_date="08.11.2026",
            booking_date="10.11.2026",
            description_lines=("Bergbahn Beispiel AG",),
            grey_subline="12345678-0 01/30; Debit card payment",
            signed_amount=Decimal("-20.00"),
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
            description_lines=("Balance closing of service prices",),
            grey_subline=None,
            signed_amount=Decimal("0.00"),
            value_date="31.10.2026",
        ),
        UbsFixtureRow(
            trade_date="25.10.2026",
            booking_date="25.10.2026",
            description_lines=("Jordan Meyer",),
            grey_subline="TRANSFER; e-banking payment order",
            signed_amount=Decimal("-500.00"),
            value_date="25.10.2026",
        ),
        UbsFixtureRow(
            trade_date="23.10.2026",
            booking_date="23.10.2026",
            description_lines=("Jordan Meyer",),
            grey_subline="e-banking credit",
            signed_amount=Decimal("1000.00"),
            value_date="23.10.2026",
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


def test_import_pdf_requires_auth(unauthenticated_client: TestClient) -> None:
    pdf_bytes = build_ubs_statement_pdf(_pipeline_rows(), account_holder="Jordan Meyer")
    res = unauthenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("ubs.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


def test_import_pdf_rejects_invalid_and_scanned_and_corrupted_pdfs(
    authenticated_client: TestClient,
) -> None:
    # 1. Non-PDF file
    res_csv = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("statement.csv", b"date,merchant,amount\n", "text/csv")},
    )
    assert res_csv.status_code == 422
    assert res_csv.json()["error"]["code"] == "INVALID_FILE_TYPE"

    # 2. Scanned image-only PDF
    res_scanned = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("scanned.pdf", build_blank_scanned_pdf(), "application/pdf")},
    )
    assert res_scanned.status_code == 422
    assert res_scanned.json()["error"]["code"] == "SCANNED_PDF_NOT_SUPPORTED"

    # 3. Unsupported bank PDF
    res_other = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("n26.pdf", build_other_bank_pdf(), "application/pdf")},
    )
    assert res_other.status_code == 422
    assert res_other.json()["error"]["code"] == "UNSUPPORTED_STATEMENT_FORMAT"

    # 4. Corrupted checksum UBS PDF
    bad_ubs = build_ubs_statement_pdf(
        _pipeline_rows(),
        account_holder="Jordan Meyer",
        override_total_debit=Decimal("-10.00"),
    )
    res_bad = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("corrupted_ubs.pdf", bad_ubs, "application/pdf")},
    )
    assert res_bad.status_code == 422
    assert res_bad.json()["error"]["code"] == "RECONCILIATION_FAILED"


def test_import_pdf_rejects_oversized_file(
    authenticated_client: TestClient,
    monkeypatch: Any,
) -> None:
    tiny_settings = Settings(
        supabase_url="https://example.supabase.co",
        database_url="sqlite://",
        max_pdf_upload_bytes=128,
    )
    monkeypatch.setattr("app.routers.imports.get_settings", lambda: tiny_settings)

    pdf_bytes = build_ubs_statement_pdf(_pipeline_rows(), account_holder="Jordan Meyer")
    assert len(pdf_bytes) > 128

    res = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("big.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 413
    assert res.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_import_pdf_end_to_end_dedup_excluded_and_dashboard_queries(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    mock_llm = _RecordingMockLlmClient(
        {
            "Mietzins": "housing",
            "ZVV": "transport",
            "Bergbahn": "transport",
            "Coop": "groceries",
        }
    )
    authenticated_client.app.dependency_overrides[get_llm_client] = lambda: mock_llm

    pdf_bytes = build_ubs_statement_pdf(
        _pipeline_rows(),
        account_holder="Jordan Meyer",
        currency="CHF",
        opening_balance=Decimal("0.00"),
        rows_per_first_page=5,
    )

    # First upload
    res = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("ubs_nov_2026.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "completed"
    assert body["fileName"] == "ubs_nov_2026.pdf"
    assert body["detectedBank"] == "UBS Switzerland"
    assert body["latestMonth"] == "2026-11"
    assert body["affectedMonths"] == ["2026-10", "2026-11"]
    assert body["summary"] == {
        "importedExpenses": 5,
        "excludedItems": 5,
        "skippedDuplicates": 0,
    }

    # Verify profile currency switched to CHF on first import
    profile_res = authenticated_client.get("/api/profile")
    assert profile_res.status_code == 200
    assert profile_res.json()["financialProfile"]["currency"] == "CHF"

    # Verify months list & auto-initialized budgets
    months_res = authenticated_client.get("/api/months")
    assert months_res.status_code == 200
    months_body = months_res.json()
    assert months_body["defaultMonth"] == "2026-11"
    assert [m["month"] for m in months_body["months"]] == ["2026-10", "2026-11"]

    # Verify November summary: Rent (1450) + ZVV (60) + 2x Bergbahn (40) = 1550.00
    nov_summary = authenticated_client.get("/api/months/2026-11/summary").json()
    assert nov_summary["currency"] == "CHF"
    assert nov_summary["budget"]["spent"] == 1550.0
    assert nov_summary["budget"]["target"] == 1500.0
    assert nov_summary["budget"]["status"] == "over_budget"
    assert nov_summary["cashflow"] == {
        "income": 6500.0,
        "saved": 4950.0,
        "savingsRatePercentage": 76.2,
        "status": "positive",
    }
    assert nov_summary["counts"] == {"transactions": 4, "excluded": 2, "openAudits": 0}

    # Verify both same-day Bergbahn charges exist in November transport transactions
    nov_transport = authenticated_client.get(
        "/api/months/2026-11/transactions", params={"categoryId": "transport"}
    ).json()
    bergbahn_items = [i for i in nov_transport["items"] if i["merchant"] == "Bergbahn Beispiel AG"]
    assert len(bergbahn_items) == 2
    assert all(i["amount"] == 20.0 for i in bergbahn_items)

    # Verify October captured the Oct 31 trade-date Coop purchase (booked Nov 2) + 3 excluded items
    oct_summary = authenticated_client.get("/api/months/2026-10/summary").json()
    assert oct_summary["budget"]["spent"] == 42.5
    assert oct_summary["cashflow"] == {
        "income": 0.0,
        "saved": None,
        "savingsRatePercentage": None,
        "status": "no_income",
    }
    assert oct_summary["counts"] == {"transactions": 1, "excluded": 3, "openAudits": 0}

    # Verify excluded items classification across Oct & Nov
    nov_excluded = authenticated_client.get("/api/months/2026-11/excluded").json()["items"]
    nov_excluded_by_merchant = {i["merchant"]: i for i in nov_excluded}
    assert nov_excluded_by_merchant["ACME SWITZERLAND GMBH"]["type"] == "income"
    assert nov_excluded_by_merchant["ACME SWITZERLAND GMBH"]["displaySign"] == "+"
    assert nov_excluded_by_merchant["ALPINE FITNESS STUDIO AG"]["type"] == "refund"
    assert nov_excluded_by_merchant["ALPINE FITNESS STUDIO AG"]["displaySign"] == "+"

    oct_excluded = authenticated_client.get("/api/months/2026-10/excluded").json()["items"]
    oct_types = sorted(i["type"] for i in oct_excluded)
    assert oct_types == ["internal_transfer", "internal_transfer", "refund"]
    for item in oct_excluded:
        if item["type"] == "internal_transfer":
            assert item["merchant"] == "Jordan Meyer"
            assert item["displaySign"] == ""
            assert item["typeLabel"] == "Internal transfer"

    # Second upload of the EXACT SAME PDF: 0 new rows, all 10 skipped as duplicates!
    mock_llm.seen_merchants.clear()
    res_dup = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("ubs_nov_2026.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_dup.status_code == 200
    dup_body = res_dup.json()
    assert dup_body["latestMonth"] is None
    assert dup_body["affectedMonths"] == []
    assert dup_body["summary"] == {
        "importedExpenses": 0,
        "excludedItems": 0,
        "skippedDuplicates": 10,
    }
    assert mock_llm.seen_merchants == []

    # Totals unchanged after duplicate upload
    nov_summary_after = authenticated_client.get("/api/months/2026-11/summary").json()
    assert nov_summary_after["budget"]["spent"] == 1550.0
    assert nov_summary_after["counts"] == {"transactions": 4, "excluded": 2, "openAudits": 0}

    # Ensure existing custom month budget is NOT overwritten on a subsequent overlapping import
    authenticated_client.put("/api/months/2026-11/budget", json={"target": 2400.0})
    extended_rows = [
        UbsFixtureRow(
            trade_date="30.11.2026",
            booking_date="30.11.2026",
            description_lines=("Swisscom (Schweiz) AG",),
            grey_subline="e-banking payment order",
            signed_amount=Decimal("-29.00"),
            value_date="30.11.2026",
        ),
        *_pipeline_rows(),
    ]
    extended_pdf = build_ubs_statement_pdf(
        extended_rows,
        account_holder="Jordan Meyer",
        currency="CHF",
        opening_balance=Decimal("0.00"),
    )
    res_ext = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("ubs_nov_2026_v2.pdf", extended_pdf, "application/pdf")},
    )
    assert res_ext.status_code == 200
    assert res_ext.json()["summary"] == {
        "importedExpenses": 1,
        "excludedItems": 0,
        "skippedDuplicates": 10,
    }
    # Existing November budget of 2400.0 was preserved
    nov_budget = db_session.scalar(
        select(MonthlyBudget).where(
            MonthlyBudget.user_id == test_user.user_id,
            MonthlyBudget.month == "2026-11",
        )
    )
    assert nov_budget is not None
    assert nov_budget.target == Decimal("2400.00")


def test_custom_merchant_rules_bypass_llm_and_invalid_llm_falls_back_to_shopping(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    # Seed profile & a custom category + saved custom rule for "Coop City Musterplatz"
    authenticated_client.get("/api/profile")
    cat_res = authenticated_client.post("/api/categories", json={"name": "Swiss Groceries"})
    assert cat_res.status_code == 201
    custom_cat_id = cat_res.json()["category"]["id"]

    db_session.add(
        Transaction(
            user_id=test_user.user_id,
            month="2026-09",
            date=dt.date(2026, 9, 15),
            merchant="Coop City Musterplatz",
            amount=Decimal("20.00"),
            kind="expense",
            category_id=custom_cat_id,
            ai_reasoning="Saved custom rule",
            short_reasoning="Saved custom rule",
            is_custom_rule=True,
            dedup_hash="seed-custom-rule-hash",
        )
    )
    db_session.commit()

    # Configure mock LLM to return an invalid categoryId for "Swisscom (Schweiz) AG"
    mock_llm = _RecordingMockLlmClient(
        category_by_substring={"Mietzins": "housing"},
        return_invalid_for={"Swisscom (Schweiz) AG"},
    )
    authenticated_client.app.dependency_overrides[get_llm_client] = lambda: mock_llm

    rows = [
        UbsFixtureRow(
            trade_date="30.11.2026",
            booking_date="30.11.2026",
            description_lines=("Swisscom (Schweiz) AG",),
            grey_subline="e-banking payment order",
            signed_amount=Decimal("-29.00"),
            value_date="30.11.2026",
        ),
        UbsFixtureRow(
            trade_date="28.11.2026",
            booking_date="30.11.2026",
            description_lines=("Coop City Musterplatz",),
            grey_subline="12345678-0 01/30; Debit card payment",
            signed_amount=Decimal("-45.00"),
            value_date="28.11.2026",
        ),
    ]
    pdf_bytes = build_ubs_statement_pdf(rows, account_holder="Jordan Meyer")
    res = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("rules_test.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200

    # Coop was resolved by saved custom rule and NEVER sent to the LLM
    assert "Coop City Musterplatz" not in mock_llm.seen_merchants
    assert mock_llm.seen_merchants == ["Swisscom (Schweiz) AG"]

    items = authenticated_client.get("/api/months/2026-11/transactions").json()["items"]
    by_merchant = {i["merchant"]: i for i in items}
    assert by_merchant["Coop City Musterplatz"]["category"]["id"] == custom_cat_id
    assert by_merchant["Coop City Musterplatz"]["isCustomRule"] is True
    # Invalid LLM category fell back safely to "shopping"
    assert by_merchant["Swisscom (Schweiz) AG"]["category"]["id"] == "shopping"
    assert by_merchant["Swisscom (Schweiz) AG"]["isCustomRule"] is False


def test_llm_outage_falls_back_safely_to_shopping(
    authenticated_client: TestClient,
) -> None:
    failing_llm = _RecordingMockLlmClient(fail=True)
    authenticated_client.app.dependency_overrides[get_llm_client] = lambda: failing_llm

    rows = [
        UbsFixtureRow(
            trade_date="15.11.2026",
            booking_date="17.11.2026",
            description_lines=("Bistro Beispiel AG",),
            grey_subline="12345678-0 01/30; Debit card payment",
            signed_amount=Decimal("-48.00"),
            value_date="15.11.2026",
        ),
    ]
    pdf_bytes = build_ubs_statement_pdf(rows, account_holder="Jordan Meyer")
    res = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("llm_fail.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200
    items = authenticated_client.get("/api/months/2026-11/transactions").json()["items"]
    assert len(items) == 1
    assert items[0]["category"]["id"] == "shopping"


def test_import_pdf_is_isolated_per_user(
    authenticated_client: TestClient,
    second_authenticated_client: TestClient,
) -> None:
    mock_llm = _RecordingMockLlmClient()
    authenticated_client.app.dependency_overrides[get_llm_client] = lambda: mock_llm
    second_authenticated_client.app.dependency_overrides[get_llm_client] = lambda: mock_llm

    rows = [
        UbsFixtureRow(
            trade_date="15.11.2026",
            booking_date="17.11.2026",
            description_lines=("Coop City Musterplatz",),
            grey_subline="12345678-0 01/30; Debit card payment",
            signed_amount=Decimal("-22.20"),
            value_date="15.11.2026",
        ),
    ]
    pdf_bytes = build_ubs_statement_pdf(rows, account_holder="Alex Miller")

    res_a = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("shared.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_a.status_code == 200
    assert res_a.json()["summary"]["importedExpenses"] == 1

    # User B uploading the same PDF still imports it cleanly (no cross-user dedup collision)
    res_b = second_authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("shared.pdf", pdf_bytes, "application/pdf")},
    )
    assert res_b.status_code == 200
    assert res_b.json()["summary"]["importedExpenses"] == 1
    assert res_b.json()["summary"]["skippedDuplicates"] == 0


def test_import_pdf_heuristic_fallback_when_no_llm_key_configured(
    authenticated_client: TestClient,
) -> None:
    authenticated_client.app.dependency_overrides[get_llm_client] = lambda: None

    rows = [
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
            description_lines=("Coop City Musterplatz",),
            grey_subline="12345678-0 01/30; Debit card payment",
            signed_amount=Decimal("-81.20"),
            value_date="29.11.2026",
        ),
        UbsFixtureRow(
            trade_date="28.11.2026",
            booking_date="28.11.2026",
            description_lines=("Swisscom (Schweiz) AG",),
            grey_subline="e-banking payment order",
            signed_amount=Decimal("-29.00"),
            value_date="28.11.2026",
        ),
    ]
    pdf_bytes = build_ubs_statement_pdf(rows, account_holder="Jordan Meyer")
    res = authenticated_client.post(
        "/api/imports/pdf",
        files={"file": ("heuristic.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200
    items = authenticated_client.get("/api/months/2026-11/transactions").json()["items"]
    by_merchant = {i["merchant"]: i["category"]["id"] for i in items}
    assert by_merchant["Muster Immobilien AG Mietzins Apt 4B"] == "housing"
    assert by_merchant["Coop City Musterplatz"] == "groceries"
    assert by_merchant["Swisscom (Schweiz) AG"] == "subscriptions"


def test_import_pdf_endpoint_credit_card_with_statement_type_and_dedup(
    authenticated_client: TestClient,
) -> None:
    authenticated_client.app.dependency_overrides[get_llm_client] = lambda: None

    cc_rows = [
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
            ),
        ),
        UbsCcFixtureRow(
            booking_date="25.11.2026",
            merchant="1.75% CHF surcharge abroad",
            mcc_label=None,
            tx_date="22.11.2026",
            amount=Decimal("3.68"),
        ),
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
    cc_pdf = build_ubs_credit_card_pdf(
        cc_rows,
        account_holder="JORDAN MEYER",
        currency="CHF",
        rows_per_detail_page=4,
        narrow_positioned_spaces=True,
    )

    # Mismatched statementType returns 422 STATEMENT_TYPE_MISMATCH
    res_wrong = authenticated_client.post(
        "/api/imports/pdf",
        data={"statementType": "ubs_bank_statement"},
        files={"file": ("cc_dec_2026.pdf", cc_pdf, "application/pdf")},
    )
    assert res_wrong.status_code == 422
    assert res_wrong.json()["error"]["code"] == "STATEMENT_TYPE_MISMATCH"

    # Correct statementType imports 7 expenses + 1 refund excluded item across 2026-11 & 2026-12
    res = authenticated_client.post(
        "/api/imports/pdf",
        data={"statementType": "ubs_credit_card_statement"},
        files={"file": ("cc_dec_2026.pdf", cc_pdf, "application/pdf")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["detectedBank"] == "UBS Switzerland (Credit Card)"
    assert body["latestMonth"] == "2026-12"
    assert body["affectedMonths"] == ["2026-11", "2026-12"]
    assert body["summary"] == {
        "importedExpenses": 7,
        "excludedItems": 1,
        "skippedDuplicates": 0,
    }

    dec_summary = authenticated_client.get("/api/months/2026-12/summary").json()
    assert dec_summary["currency"] == "CHF"
    assert dec_summary["budget"]["spent"] == 41.5
    assert dec_summary["counts"] == {"transactions": 3, "excluded": 1, "openAudits": 0}

    dec_excluded = authenticated_client.get("/api/months/2026-12/excluded").json()["items"]
    assert len(dec_excluded) == 1
    assert dec_excluded[0]["type"] == "refund"
    assert dec_excluded[0]["amount"] == 40.0
    assert dec_excluded[0]["displaySign"] == "+"

    nov_items = authenticated_client.get("/api/months/2026-11/transactions").json()["items"]
    nov_cats = {i["merchant"]: i["category"]["id"] for i in nov_items}
    assert nov_cats["Migros Markt Musterplatz"] == "groceries"
    assert nov_cats["CAFE BEISPIEL ZUERICH"] == "dining"
    assert nov_cats["Grand Example Hotel London GB"] == "entertainment"

    # Re-uploading exact same credit card PDF skips all 8 rows cleanly
    res_dup = authenticated_client.post(
        "/api/imports/pdf",
        data={"statementType": "ubs_credit_card_statement"},
        files={"file": ("cc_dec_2026.pdf", cc_pdf, "application/pdf")},
    )
    assert res_dup.status_code == 200
    assert res_dup.json()["latestMonth"] is None
    assert res_dup.json()["summary"] == {
        "importedExpenses": 0,
        "excludedItems": 0,
        "skippedDuplicates": 8,
    }
