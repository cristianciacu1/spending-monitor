import datetime as dt
import uuid
from decimal import Decimal

import pytest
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
                first_name=(user.full_name or "User").split()[0],
                initials="UU",
                currency="EUR",
            )
        )
        db.commit()


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/months", None),
        ("GET", "/api/months/2026-12/summary", None),
        ("PUT", "/api/months/2026-12/budget", {"target": 1500.0}),
        ("GET", "/api/months/2026-12/excluded", None),
        ("GET", "/api/months/2026-12/transactions", None),
        ("PATCH", f"/api/transactions/{uuid.uuid4()}", {"categoryId": "dining"}),
        ("GET", "/api/categories", None),
        ("POST", "/api/categories", {"name": "Books"}),
        ("DELETE", "/api/categories/books", None),
    ],
)
def test_all_phase4_endpoints_require_authentication(
    unauthenticated_client: TestClient,
    method: str,
    path: str,
    payload: dict | None,
) -> None:
    response = unauthenticated_client.request(method, path, json=payload)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_openapi_exposes_all_11_non_csv_v1_endpoints(
    unauthenticated_client: TestClient,
) -> None:
    openapi = unauthenticated_client.get("/openapi.json").json()
    paths = openapi["paths"]

    expected = {
        ("/api/profile", "get"),
        ("/api/profile", "patch"),
        ("/api/months", "get"),
        ("/api/months/{month}/summary", "get"),
        ("/api/months/{month}/budget", "put"),
        ("/api/months/{month}/excluded", "get"),
        ("/api/months/{month}/transactions", "get"),
        ("/api/transactions/{transactionId}", "patch"),
        ("/api/categories", "get"),
        ("/api/categories", "post"),
        ("/api/categories/{categoryId}", "delete"),
    }
    for path, method in expected:
        assert path in paths, f"Missing path in OpenAPI: {path}"
        assert method in paths[path], f"Missing method {method.upper()} on {path}"


def test_strict_user_isolation_across_months_transactions_and_categories(
    authenticated_client: TestClient,
    second_authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
    second_user: AuthenticatedUser,
) -> None:
    _seed_user(db_session, test_user)
    _seed_user(db_session, second_user)

    # User B sets a budget, creates a custom category, and has expense + excluded transactions
    b_cat_res = second_authenticated_client.post(
        "/api/categories", json={"name": "Home Office"}
    )
    assert b_cat_res.status_code == 201
    b_cat_id = b_cat_res.json()["category"]["id"]

    db_session.add(
        MonthlyBudget(user_id=second_user.user_id, month="2026-12", target=Decimal("2000.00"))
    )
    b_tx = Transaction(
        id=uuid.uuid4(),
        user_id=second_user.user_id,
        month="2026-12",
        date=dt.date(2026, 12, 5),
        merchant="Secret B Purchase",
        amount=Decimal("250.00"),
        kind="expense",
        category_id=b_cat_id,
        ai_reasoning="User B custom category",
        dedup_hash=uuid.uuid4().hex,
    )
    b_excluded = Transaction(
        id=uuid.uuid4(),
        user_id=second_user.user_id,
        month="2026-12",
        date=dt.date(2026, 12, 1),
        merchant="User B Salary",
        amount=Decimal("5000.00"),
        kind="income",
        category_id=None,
        ai_reasoning="",
        dedup_hash=uuid.uuid4().hex,
    )
    a_tx = Transaction(
        id=uuid.uuid4(),
        user_id=test_user.user_id,
        month="2026-11",
        date=dt.date(2026, 11, 10),
        merchant="User A Coffee",
        amount=Decimal("5.00"),
        kind="expense",
        category_id="dining",
        ai_reasoning="Coffee shop",
        dedup_hash=uuid.uuid4().hex,
    )
    db_session.add_all([b_tx, b_excluded, a_tx])
    db_session.commit()

    # 1. User A does NOT see User B's 2026-12 month, summary, excluded, or transactions
    a_months = authenticated_client.get("/api/months").json()
    assert [m["month"] for m in a_months["months"]] == ["2026-11"]

    a_dec_summary = authenticated_client.get("/api/months/2026-12/summary").json()
    assert a_dec_summary["budget"]["spent"] == 0.0
    assert a_dec_summary["budget"]["status"] == "no_budget"
    assert a_dec_summary["cashflow"] == {
        "income": 0.0,
        "saved": None,
        "savingsRatePercentage": None,
        "status": "no_income",
    }
    assert a_dec_summary["counts"] == {"transactions": 0, "excluded": 0, "openAudits": 0}
    assert a_dec_summary["categoryBreakdown"] == []

    a_dec_excluded = authenticated_client.get("/api/months/2026-12/excluded").json()
    assert a_dec_excluded["items"] == []

    a_dec_txs = authenticated_client.get("/api/months/2026-12/transactions").json()
    assert a_dec_txs["items"] == []
    assert a_dec_txs["totalMonthTransactionCount"] == 0

    # 2. User A cannot see or filter by User B's custom category
    a_cats = authenticated_client.get("/api/categories").json()
    assert a_cats["custom"] == []

    a_filter_b_cat = authenticated_client.get(
        f"/api/months/2026-11/transactions?categoryId={b_cat_id}"
    )
    assert a_filter_b_cat.status_code == 404

    # 3. User A cannot patch User B's transaction or assign User B's category to User A's tx
    assert (
        authenticated_client.patch(
            f"/api/transactions/{b_tx.id}", json={"categoryId": "dining"}
        ).status_code
        == 404
    )
    assert (
        authenticated_client.patch(
            f"/api/transactions/{a_tx.id}", json={"categoryId": b_cat_id}
        ).status_code
        == 404
    )

    # 4. User A cannot delete User B's custom category
    assert authenticated_client.delete(f"/api/categories/{b_cat_id}").status_code == 404

    # 5. User A cannot attach a newly created category to User B's transaction
    assert (
        authenticated_client.post(
            "/api/categories",
            json={"name": "Sneaky", "assignToTransactionId": str(b_tx.id)},
        ).status_code
        == 404
    )

    # 6. User A CAN create their own custom category with the same name ("Home Office")
    a_cat_res = authenticated_client.post(
        "/api/categories", json={"name": "Home Office"}
    )
    assert a_cat_res.status_code == 201
    a_cat_id = a_cat_res.json()["category"]["id"]
    assert a_cat_id != b_cat_id
    assert a_cat_id.startswith("home-office-")
