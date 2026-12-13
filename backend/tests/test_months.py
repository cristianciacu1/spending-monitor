import datetime as dt
import uuid
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser
from app.models import MonthlyBudget, Transaction, UserProfile


def _seed_user(db: Session, user: AuthenticatedUser) -> None:
    if db.get(UserProfile, user.user_id) is None:
        db.add(
            UserProfile(
                user_id=user.user_id,
                email=user.email,
                name=user.full_name or "User",
                first_name="Jordan",
                initials="JM",
                currency="EUR",
            )
        )
        db.commit()


def _add_tx(
    db: Session,
    *,
    user_id: uuid.UUID,
    date: dt.date,
    merchant: str,
    amount: str,
    kind: str = "expense",
    category_id: str | None = "dining",
    ai_reasoning: str = "Matched merchant.",
    short_reasoning: str | None = None,
    tx_id: uuid.UUID | None = None,
) -> Transaction:
    tx = Transaction(
        id=tx_id or uuid.uuid4(),
        user_id=user_id,
        month=date.strftime("%Y-%m"),
        date=date,
        merchant=merchant,
        amount=Decimal(amount),
        kind=kind,
        category_id=category_id if kind == "expense" else None,
        ai_reasoning=ai_reasoning,
        short_reasoning=short_reasoning,
        dedup_hash=uuid.uuid4().hex,
    )
    db.add(tx)
    db.commit()
    return tx


def test_list_months_empty_user(authenticated_client: TestClient) -> None:
    response = authenticated_client.get("/api/months")
    assert response.status_code == 200
    assert response.json() == {
        "currency": "EUR",
        "defaultMonth": None,
        "months": [],
    }


def test_list_months_unions_transactions_and_budgets_sorted_asc(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    _seed_user(db_session, test_user)

    # 2026-10: over budget (1548 vs 1500)
    db_session.add(
        MonthlyBudget(user_id=test_user.user_id, month="2026-10", target=Decimal("1500.00"))
    )
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 10, 15),
        merchant="Rent & Expenses",
        amount="1548.00",
        category_id="housing",
    )

    # 2026-11: no budget row at all (only expenses)
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 11, 20),
        merchant="REWE",
        amount="120.50",
        category_id="groceries",
    )

    # 2026-12: budget configured, 0 transactions
    db_session.add(
        MonthlyBudget(user_id=test_user.user_id, month="2026-12", target=Decimal("1500.00"))
    )
    db_session.commit()

    response = authenticated_client.get("/api/months")
    assert response.status_code == 200
    assert response.json() == {
        "currency": "EUR",
        "defaultMonth": "2026-12",
        "months": [
            {
                "month": "2026-10",
                "budget": {
                    "spent": 1548.0,
                    "target": 1500.0,
                    "remaining": 0.0,
                    "overBy": 48.0,
                    "spentPercentage": 103.2,
                    "progressBarPercentage": 100.0,
                    "status": "over_budget",
                },
            },
            {
                "month": "2026-11",
                "budget": {
                    "spent": 120.5,
                    "target": None,
                    "remaining": None,
                    "overBy": None,
                    "spentPercentage": None,
                    "progressBarPercentage": 0.0,
                    "status": "no_budget",
                },
            },
            {
                "month": "2026-12",
                "budget": {
                    "spent": 0.0,
                    "target": 1500.0,
                    "remaining": 1500.0,
                    "overBy": 0.0,
                    "spentPercentage": 0.0,
                    "progressBarPercentage": 0.0,
                    "status": "on_track",
                },
            },
        ],
    }


def test_month_summary_breakdown_sorting_omits_zero_spend_and_excludes_non_expenses(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    _seed_user(db_session, test_user)
    db_session.add_all(
        [
            MonthlyBudget(user_id=test_user.user_id, month="2026-11", target=Decimal("1400.00")),
            MonthlyBudget(user_id=test_user.user_id, month="2026-12", target=Decimal("1500.00")),
            MonthlyBudget(user_id=test_user.user_id, month="2027-01", target=Decimal("1600.00")),
        ]
    )
    db_session.commit()

    # Housing: 520.00 (2 tx)
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 1),
        merchant="Rent",
        amount="450.00",
        category_id="housing",
    )
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 2),
        merchant="Vattenfall",
        amount="70.00",
        category_id="housing",
    )
    # Tie on spent (100.00) between Groceries & Dining -> tie-breaker: Dining < Groceries
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 5),
        merchant="REWE",
        amount="100.00",
        category_id="groceries",
    )
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 6),
        merchant="Uber Eats",
        amount="100.00",
        category_id="dining",
    )
    # Excluded items should NOT affect spent or categoryBreakdown, only counts.excluded
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 1),
        merchant="Acme Payroll",
        amount="3450.00",
        kind="income",
    )
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 3),
        merchant="Vault Transfer",
        amount="400.00",
        kind="internal_transfer",
    )

    response = authenticated_client.get("/api/months/2026-12/summary")
    assert response.status_code == 200
    body = response.json()

    assert body["month"] == "2026-12"
    assert body["currency"] == "EUR"
    assert body["navigation"] == {"prevMonth": "2026-11", "nextMonth": "2027-01"}
    assert body["counts"] == {"transactions": 4, "excluded": 2, "openAudits": 0}
    assert body["budget"] == {
        "spent": 720.0,
        "target": 1500.0,
        "remaining": 780.0,
        "overBy": 0.0,
        "spentPercentage": 48.0,
        "progressBarPercentage": 48.0,
        "status": "on_track",
    }
    assert body["cashflow"] == {
        "income": 3450.0,
        "saved": 2730.0,
        "savingsRatePercentage": 79.1,
        "status": "positive",
    }

    # Only the 3 categories with spend > 0 are returned; 0-spend categories omitted
    breakdown = body["categoryBreakdown"]
    assert [row["category"]["id"] for row in breakdown] == ["housing", "dining", "groceries"]
    assert breakdown[0] == {
        "category": {
            "id": "housing",
            "name": "Housing & Utilities",
            "shortName": "Housing",
            "color": "#2b4c59",
            "isCustom": False,
        },
        "spent": 520.0,
        "sharePercentage": 72.2,
        "transactionCount": 2,
        "hasAuditFlag": False,
    }
    assert breakdown[1]["spent"] == 100.0
    assert breakdown[1]["sharePercentage"] == 13.9
    assert breakdown[2]["spent"] == 100.0
    assert breakdown[2]["sharePercentage"] == 13.9


def test_month_summary_with_zero_transactions_and_no_budget(
    authenticated_client: TestClient,
) -> None:
    response = authenticated_client.get("/api/months/2026-12/summary")
    assert response.status_code == 200
    assert response.json() == {
        "month": "2026-12",
        "currency": "EUR",
        "navigation": {"prevMonth": None, "nextMonth": None},
        "budget": {
            "spent": 0.0,
            "target": None,
            "remaining": None,
            "overBy": None,
            "spentPercentage": None,
            "progressBarPercentage": 0.0,
            "status": "no_budget",
        },
        "cashflow": {
            "income": 0.0,
            "saved": None,
            "savingsRatePercentage": None,
            "status": "no_income",
        },
        "counts": {"transactions": 0, "excluded": 0, "openAudits": 0},
        "categoryBreakdown": [],
    }


def test_month_summary_cashflow_handles_deficit_and_ignores_refunds_and_transfers(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    _seed_user(db_session, test_user)

    # Deficit month (income < spent) plus refund & transfer that must not count as income
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 1),
        merchant="Employer Payroll",
        amount="2000.00",
        kind="income",
    )
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 2),
        merchant="Side Bonus",
        amount="500.00",
        kind="income",
    )
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 4),
        merchant="Store Refund",
        amount="300.00",
        kind="refund",
    )
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 5),
        merchant="Own Savings Transfer",
        amount="1000.00",
        kind="internal_transfer",
    )
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 10),
        merchant="Major Expense",
        amount="2875.00",
        kind="expense",
        category_id="housing",
    )

    dec_res = authenticated_client.get("/api/months/2026-12/summary")
    assert dec_res.status_code == 200
    assert dec_res.json()["cashflow"] == {
        "income": 2500.0,
        "saved": -375.0,
        "savingsRatePercentage": -15.0,
        "status": "deficit",
    }

    # Month with only a refund and an expense -> no_income
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 11, 3),
        merchant="Card Refund",
        amount="80.00",
        kind="refund",
    )
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 11, 5),
        merchant="Groceries",
        amount="120.00",
        kind="expense",
        category_id="groceries",
    )

    nov_res = authenticated_client.get("/api/months/2026-11/summary")
    assert nov_res.status_code == 200
    assert nov_res.json()["cashflow"] == {
        "income": 0.0,
        "saved": None,
        "savingsRatePercentage": None,
        "status": "no_income",
    }


def test_put_month_budget_upsert_clear_and_validation(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    _seed_user(db_session, test_user)
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 10),
        merchant="Rent",
        amount="1420.00",
        category_id="housing",
    )

    # Create new budget
    put_res = authenticated_client.put("/api/months/2026-12/budget", json={"target": 1600.0})
    assert put_res.status_code == 200
    assert put_res.json() == {
        "month": "2026-12",
        "currency": "EUR",
        "budget": {
            "spent": 1420.0,
            "target": 1600.0,
            "remaining": 180.0,
            "overBy": 0.0,
            "spentPercentage": 88.8,
            "progressBarPercentage": 88.8,
            "status": "on_track",
        },
    }

    # Lower budget so month becomes over_budget (with rounding)
    over_res = authenticated_client.put("/api/months/2026-12/budget", json={"target": 1000.555})
    assert over_res.status_code == 200
    assert over_res.json()["budget"] == {
        "spent": 1420.0,
        "target": 1000.56,
        "remaining": 0.0,
        "overBy": 419.44,
        "spentPercentage": 141.9,
        "progressBarPercentage": 100.0,
        "status": "over_budget",
    }

    # Clear budget (target = null -> no_budget)
    clear_res = authenticated_client.put("/api/months/2026-12/budget", json={"target": None})
    assert clear_res.status_code == 200
    assert clear_res.json()["budget"] == {
        "spent": 1420.0,
        "target": None,
        "remaining": None,
        "overBy": None,
        "spentPercentage": None,
        "progressBarPercentage": 0.0,
        "status": "no_budget",
    }

    # Validation errors
    zero_res = authenticated_client.put("/api/months/2026-12/budget", json={"target": 0})
    assert zero_res.status_code == 422
    assert zero_res.json()["error"]["code"] == "VALIDATION_ERROR"

    neg_res = authenticated_client.put("/api/months/2026-12/budget", json={"target": -50})
    assert neg_res.status_code == 422

    tiny_res = authenticated_client.put("/api/months/2026-12/budget", json={"target": 0.001})
    assert tiny_res.status_code == 400
    assert tiny_res.json()["error"]["code"] == "INVALID_BUDGET_TARGET"

    bad_month = authenticated_client.put("/api/months/2026-99/budget", json={"target": 1500})
    assert bad_month.status_code == 400
    assert bad_month.json()["error"]["code"] == "INVALID_MONTH"


def test_get_month_excluded_maps_types_and_sorts_date_desc_id_desc(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    _seed_user(db_session, test_user)

    # Regular expense (must not appear)
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 10),
        merchant="Coffee",
        amount="4.50",
        kind="expense",
        category_id="dining",
    )

    id_low = uuid.UUID("00000000-0000-4000-8000-000000000001")
    id_high = uuid.UUID("ffffffff-ffff-4fff-8fff-ffffffffffff")

    tx_income = _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 1),
        merchant="Acme GmbH Payroll",
        amount="3450.00",
        kind="income",
    )
    tx_refund = _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 5),
        merchant="Zalando Refund",
        amount="54.20",
        kind="refund",
        tx_id=id_high,
    )
    tx_transfer = _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 5),
        merchant="Transfer to Savings Vault",
        amount="400.00",
        kind="internal_transfer",
        tx_id=id_low,
    )

    response = authenticated_client.get("/api/months/2026-12/excluded")
    assert response.status_code == 200
    assert response.json() == {
        "month": "2026-12",
        "currency": "EUR",
        "items": [
            {
                "id": str(tx_refund.id),
                "date": "2026-12-05",
                "merchant": "Zalando Refund",
                "amount": 54.2,
                "type": "refund",
                "typeLabel": "Refund",
                "displaySign": "+",
            },
            {
                "id": str(tx_transfer.id),
                "date": "2026-12-05",
                "merchant": "Transfer to Savings Vault",
                "amount": 400.0,
                "type": "internal_transfer",
                "typeLabel": "Internal transfer",
                "displaySign": "",
            },
            {
                "id": str(tx_income.id),
                "date": "2026-12-01",
                "merchant": "Acme GmbH Payroll",
                "amount": 3450.0,
                "type": "income",
                "typeLabel": "Income",
                "displaySign": "+",
            },
        ],
    }

    bad_month = authenticated_client.get("/api/months/bad/excluded")
    assert bad_month.status_code == 400
    assert bad_month.json()["error"]["code"] == "INVALID_MONTH"
