import datetime as dt
import uuid
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser
from app.constants import CUSTOM_CATEGORY_PALETTE, PREDEFINED_CATEGORIES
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


def _add_expense(
    db: Session,
    *,
    user_id: uuid.UUID,
    merchant: str,
    amount: str,
    category_id: str = "shopping",
) -> Transaction:
    tx = Transaction(
        id=uuid.uuid4(),
        user_id=user_id,
        month="2026-12",
        date=dt.date(2026, 12, 6),
        merchant=merchant,
        amount=Decimal(amount),
        kind="expense",
        category_id=category_id,
        ai_reasoning="Initial reasoning.",
        dedup_hash=uuid.uuid4().hex,
    )
    db.add(tx)
    db.commit()
    return tx


def test_list_categories_partitions_custom_and_predefined(
    authenticated_client: TestClient,
) -> None:
    res = authenticated_client.get("/api/categories")
    assert res.status_code == 200
    body = res.json()
    assert body["custom"] == []
    assert [c["id"] for c in body["predefined"]] == [c["id"] for c in PREDEFINED_CATEGORIES]
    assert all(c["isCustom"] is False for c in body["predefined"])


def test_create_category_standalone_and_with_transaction_assignment(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    _seed_user(db_session, test_user)
    tx = _add_expense(
        db_session,
        user_id=test_user.user_id,
        merchant="Muji Berlin Ku-Damm",
        amount="19.50",
        category_id="shopping",
    )

    # Create standalone custom category
    res1 = authenticated_client.post("/api/categories", json={"name": "  Pet   Care  "})
    assert res1.status_code == 201
    assert res1.json() == {
        "category": {
            "id": "pet-care",
            "name": "Pet Care",
            "shortName": "Pet Care",
            "color": CUSTOM_CATEGORY_PALETTE[0],
            "isCustom": True,
        },
        "updatedTransaction": None,
    }

    # Create second custom category & assign to transaction atomically
    res2 = authenticated_client.post(
        "/api/categories",
        json={"name": "Home Office", "assignToTransactionId": str(tx.id)},
    )
    assert res2.status_code == 201
    assert res2.json() == {
        "category": {
            "id": "home-office",
            "name": "Home Office",
            "shortName": "Home Office",
            "color": CUSTOM_CATEGORY_PALETTE[1],
            "isCustom": True,
        },
        "updatedTransaction": {
            "id": str(tx.id),
            "month": "2026-12",
            "date": "2026-12-06",
            "merchant": "Muji Berlin Ku-Damm",
            "amount": 19.5,
            "category": {
                "id": "home-office",
                "name": "Home Office",
                "shortName": "Home Office",
                "color": CUSTOM_CATEGORY_PALETTE[1],
                "isCustom": True,
            },
            "aiReasoning": "Assigned to your saved custom category 'Home Office'.",
            "shortReasoning": "Saved custom rule",
            "isAuditFlagged": False,
            "isCustomRule": True,
        },
    }

    # Catalog lists both custom categories sorted alphabetically
    catalog = authenticated_client.get("/api/categories").json()
    assert [c["id"] for c in catalog["custom"]] == ["home-office", "pet-care"]


def test_create_category_validation_duplicates_and_rollback(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    # Blank name rejected
    blank = authenticated_client.post("/api/categories", json={"name": "   "})
    assert blank.status_code == 400
    assert blank.json()["error"]["code"] == "INVALID_CATEGORY_NAME"

    # Duplicate of predefined category rejected (case-insensitive)
    dup_predef = authenticated_client.post("/api/categories", json={"name": "groceries"})
    assert dup_predef.status_code == 409
    assert dup_predef.json()["error"]["code"] == "CATEGORY_ALREADY_EXISTS"

    # Create once, then duplicate with different casing rejected
    first_custom = authenticated_client.post("/api/categories", json={"name": "Side Project"})
    assert first_custom.status_code == 201
    dup_custom = authenticated_client.post("/api/categories", json={"name": "side project"})
    assert dup_custom.status_code == 409
    assert dup_custom.json()["error"]["code"] == "CATEGORY_ALREADY_EXISTS"

    # Missing assignToTransactionId fails with 404 and does NOT persist the category
    missing_tx = authenticated_client.post(
        "/api/categories",
        json={"name": "Travel Gear", "assignToTransactionId": str(uuid.uuid4())},
    )
    assert missing_tx.status_code == 404
    assert missing_tx.json()["error"]["code"] == "TRANSACTION_NOT_FOUND"
    assert db_session.scalar(select(Category).where(Category.name == "Travel Gear")) is None


def test_delete_category_reassigns_transactions_and_blocks_predefined(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    _seed_user(db_session, test_user)

    create_res = authenticated_client.post("/api/categories", json={"name": "Home Office"})
    assert create_res.status_code == 201
    cat_id = create_res.json()["category"]["id"]

    tx1 = _add_expense(
        db_session,
        user_id=test_user.user_id,
        merchant="Muji",
        amount="19.50",
        category_id=cat_id,
    )
    tx2 = _add_expense(
        db_session,
        user_id=test_user.user_id,
        merchant="IKEA",
        amount="89.00",
        category_id=cat_id,
    )
    tx_other = _add_expense(
        db_session,
        user_id=test_user.user_id,
        merchant="REWE",
        amount="30.00",
        category_id="groceries",
    )

    # Deleting predefined category returns 400
    predef_del = authenticated_client.delete("/api/categories/housing")
    assert predef_del.status_code == 400
    assert predef_del.json()["error"]["code"] == "CANNOT_DELETE_PREDEFINED_CATEGORY"

    # Deleting unknown category returns 404
    missing_del = authenticated_client.delete("/api/categories/nonexistent")
    assert missing_del.status_code == 404
    assert missing_del.json()["error"]["code"] == "CATEGORY_NOT_FOUND"

    # Deleting custom category reassigns its 2 transactions to 'shopping'
    del_res = authenticated_client.delete(f"/api/categories/{cat_id}")
    assert del_res.status_code == 200
    assert del_res.json() == {
        "deletedCategoryId": cat_id,
        "reassignedToCategoryId": "shopping",
        "reassignedTransactionCount": 2,
    }

    db_session.expire_all()
    assert db_session.get(Category, cat_id) is None
    assert db_session.get(Transaction, tx1.id).category_id == "shopping"
    assert db_session.get(Transaction, tx1.id).is_custom_rule is False
    assert db_session.get(Transaction, tx2.id).category_id == "shopping"
    assert db_session.get(Transaction, tx_other.id).category_id == "groceries"
