import datetime as dt
import uuid
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser
from app.models import Category, Transaction, UserProfile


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
    category_id: str | None = "dining",
    kind: str = "expense",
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


def test_list_month_transactions_sorting_filtering_and_category_summary(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    _seed_user(db_session, test_user)

    id_low = uuid.UUID("00000000-0000-4000-8000-000000000010")
    id_high = uuid.UUID("ffffffff-ffff-4fff-8fff-fffffffffff0")

    tx_rent = _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 1),
        merchant="Apartment Rent",
        amount="520.00",
        category_id="housing",
        ai_reasoning="Recurring monthly apartment rent transfer.",
    )
    tx_uber_1 = _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 11),
        merchant="Uber Eats — Thai Basil",
        amount="31.40",
        category_id="dining",
        ai_reasoning="Matched merchant 'Uber Eats' to food delivery orders.",
        short_reasoning="Matched merchant 'Uber Eats' to food delivery",
        tx_id=id_high,
    )
    tx_uber_2 = _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 11),
        merchant="Cafe Bonanza",
        amount="48.60",
        category_id="dining",
        ai_reasoning="Specialty coffee shop purchase.",
        tx_id=id_low,
    )
    # Excluded row must be ignored
    _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 12),
        merchant="Payroll",
        amount="3000.00",
        kind="income",
    )

    # 1. Unfiltered
    all_res = authenticated_client.get("/api/months/2026-12/transactions")
    assert all_res.status_code == 200
    all_body = all_res.json()
    assert all_body["month"] == "2026-12"
    assert all_body["currency"] == "EUR"
    assert all_body["totalMonthTransactionCount"] == 3
    assert all_body["filteredCount"] == 3
    assert all_body["filteredTotalSpent"] == 600.0
    assert all_body["categorySummary"] is None
    assert [item["id"] for item in all_body["items"]] == [
        str(tx_uber_1.id),
        str(tx_uber_2.id),
        str(tx_rent.id),
    ]
    assert all_body["items"][0] == {
        "id": str(tx_uber_1.id),
        "month": "2026-12",
        "date": "2026-12-11",
        "merchant": "Uber Eats — Thai Basil",
        "amount": 31.4,
        "category": {
            "id": "dining",
            "name": "Dining & Delivery",
            "shortName": "Dining",
            "color": "#b85d3b",
            "isCustom": False,
        },
        "aiReasoning": "Matched merchant 'Uber Eats' to food delivery orders.",
        "shortReasoning": "Matched merchant 'Uber Eats' to food delivery",
        "isAuditFlagged": False,
        "isCustomRule": False,
    }

    # 2. Filtered by categoryId=dining
    cat_res = authenticated_client.get("/api/months/2026-12/transactions?categoryId=dining")
    assert cat_res.status_code == 200
    cat_body = cat_res.json()
    assert cat_body["totalMonthTransactionCount"] == 3
    assert cat_body["filteredCount"] == 2
    assert cat_body["filteredTotalSpent"] == 80.0
    assert cat_body["categorySummary"] == {
        "category": {
            "id": "dining",
            "name": "Dining & Delivery",
            "shortName": "Dining",
            "color": "#b85d3b",
            "isCustom": False,
        },
        "spent": 80.0,
        "sharePercentage": 13.3,
        "transactionCount": 2,
        "hasAuditFlag": False,
    }

    # 3. Filtered by categoryId with 0 transactions in this month
    empty_cat_res = authenticated_client.get(
        "/api/months/2026-12/transactions?categoryId=transport"
    )
    assert empty_cat_res.status_code == 200
    empty_cat_body = empty_cat_res.json()
    assert empty_cat_body["totalMonthTransactionCount"] == 3
    assert empty_cat_body["filteredCount"] == 0
    assert empty_cat_body["filteredTotalSpent"] == 0.0
    assert empty_cat_body["items"] == []
    assert empty_cat_body["categorySummary"] == {
        "category": {
            "id": "transport",
            "name": "Transport & Commuting",
            "shortName": "Transport",
            "color": "#546e7a",
            "isCustom": False,
        },
        "spent": 0.0,
        "sharePercentage": 0.0,
        "transactionCount": 0,
        "hasAuditFlag": False,
    }

    # 4. Unknown categoryId returns 404
    missing_cat = authenticated_client.get(
        "/api/months/2026-12/transactions?categoryId=does-not-exist"
    )
    assert missing_cat.status_code == 404
    assert missing_cat.json()["error"]["code"] == "CATEGORY_NOT_FOUND"

    # 5. Case-insensitive search across merchant, aiReasoning, and category.name
    by_merchant = authenticated_client.get("/api/months/2026-12/transactions?search=thai basil")
    assert by_merchant.status_code == 200
    assert [item["id"] for item in by_merchant.json()["items"]] == [str(tx_uber_1.id)]

    by_reasoning = authenticated_client.get("/api/months/2026-12/transactions?search=SPECIALTY")
    assert by_reasoning.status_code == 200
    assert [item["id"] for item in by_reasoning.json()["items"]] == [str(tx_uber_2.id)]

    by_cat_name = authenticated_client.get("/api/months/2026-12/transactions?search=utilities")
    assert by_cat_name.status_code == 200
    assert [item["id"] for item in by_cat_name.json()["items"]] == [str(tx_rent.id)]

    # 6. Combined categoryId + search keeps categorySummary as category's month totals
    combined = authenticated_client.get(
        "/api/months/2026-12/transactions?categoryId=dining&search=bonanza"
    )
    assert combined.status_code == 200
    combined_body = combined.json()
    assert combined_body["totalMonthTransactionCount"] == 3
    assert combined_body["filteredCount"] == 1
    assert combined_body["filteredTotalSpent"] == 48.6
    assert combined_body["categorySummary"]["spent"] == 80.0
    assert combined_body["categorySummary"]["transactionCount"] == 2


def test_patch_transaction_category_updates_predefined_and_custom(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    _seed_user(db_session, test_user)
    custom_cat = Category(
        id="pet-care",
        user_id=test_user.user_id,
        name="Pet Care",
        short_name="Pet Care",
        color="#8c5e73",
        is_custom=True,
    )
    db_session.add(custom_cat)
    db_session.commit()

    tx = _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 8),
        merchant="Fressnapf Berlin",
        amount="29.90",
        category_id="shopping",
    )
    income_tx = _add_tx(
        db_session,
        user_id=test_user.user_id,
        date=dt.date(2026, 12, 1),
        merchant="Payroll",
        amount="3000.00",
        kind="income",
    )

    # Reassign to custom category
    res_custom = authenticated_client.patch(
        f"/api/transactions/{tx.id}",
        json={"categoryId": "pet-care"},
    )
    assert res_custom.status_code == 200
    assert res_custom.json() == {
        "id": str(tx.id),
        "month": "2026-12",
        "date": "2026-12-08",
        "merchant": "Fressnapf Berlin",
        "amount": 29.9,
        "category": {
            "id": "pet-care",
            "name": "Pet Care",
            "shortName": "Pet Care",
            "color": "#8c5e73",
            "isCustom": True,
        },
        "aiReasoning": "Assigned to your saved custom category 'Pet Care'.",
        "shortReasoning": "Saved custom rule",
        "isAuditFlagged": False,
        "isCustomRule": True,
    }

    # Reassign back to predefined category
    res_predef = authenticated_client.patch(
        f"/api/transactions/{tx.id}",
        json={"categoryId": "groceries"},
    )
    assert res_predef.status_code == 200
    body = res_predef.json()
    assert body["category"]["id"] == "groceries"
    assert body["isCustomRule"] is False
    assert body["aiReasoning"] == "Updated to Groceries by you."
    assert body["shortReasoning"] == "Categorized as Groceries"

    # Error cases
    not_found_tx = authenticated_client.patch(
        f"/api/transactions/{uuid.uuid4()}",
        json={"categoryId": "groceries"},
    )
    assert not_found_tx.status_code == 404
    assert not_found_tx.json()["error"]["code"] == "TRANSACTION_NOT_FOUND"

    invalid_uuid = authenticated_client.patch(
        "/api/transactions/not-a-uuid",
        json={"categoryId": "groceries"},
    )
    assert invalid_uuid.status_code == 404

    missing_cat = authenticated_client.patch(
        f"/api/transactions/{tx.id}",
        json={"categoryId": "unknown-cat"},
    )
    assert missing_cat.status_code == 404
    assert missing_cat.json()["error"]["code"] == "CATEGORY_NOT_FOUND"

    excluded_patch = authenticated_client.patch(
        f"/api/transactions/{income_tx.id}",
        json={"categoryId": "groceries"},
    )
    assert excluded_patch.status_code == 400
    assert excluded_patch.json()["error"]["code"] == "INVALID_TRANSACTION_KIND"
