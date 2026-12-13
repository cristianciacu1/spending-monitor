from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser, get_current_user
from app.db import get_db
from app.errors import ApiError
from app.models import Category, Transaction
from app.schemas import (
    CategorySpendSummary,
    MonthTransactionsResponse,
    TransactionItem,
    UpdateTransactionCategoryRequest,
)
from app.services.budget import (
    ZERO_MONEY,
    compute_share_percentage,
    quantize_money,
    validate_iso_month,
)
from app.services.common import (
    apply_category_assignment,
    get_accessible_category,
    get_or_create_profile,
    parse_transaction_uuid,
    to_category_ref,
    to_transaction_item,
)

router = APIRouter(prefix="/api", tags=["transactions"])


def _escape_like_pattern(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@router.get("/months/{month}/transactions", response_model=MonthTransactionsResponse)
def list_month_transactions(
    month: str,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    category_id: Annotated[str | None, Query(alias="categoryId")] = None,
    search: Annotated[str | None, Query()] = None,
) -> MonthTransactionsResponse:
    validate_iso_month(month)
    profile = get_or_create_profile(db, current_user)
    user_id = profile.user_id

    normalized_category_id = (
        category_id.strip() if category_id is not None and category_id.strip() else None
    )
    search_term = search.strip() if search is not None and search.strip() else None

    selected_category: Category | None = None
    if normalized_category_id is not None:
        selected_category = get_accessible_category(db, user_id, normalized_category_id)
        if selected_category is None:
            raise ApiError(
                status_code=404,
                code="CATEGORY_NOT_FOUND",
                message=f"Category '{normalized_category_id}' not found.",
            )

    month_stats = db.execute(
        select(
            func.count(Transaction.id).label("tx_count"),
            func.coalesce(func.sum(Transaction.amount), 0).label("spent"),
        ).where(
            Transaction.user_id == user_id,
            Transaction.month == month,
            Transaction.kind == "expense",
        )
    ).one()
    total_month_transaction_count = int(month_stats.tx_count or 0)
    total_month_spent = Decimal(month_stats.spent or 0)

    query = (
        select(Transaction, Category)
        .join(Category, Transaction.category_id == Category.id)
        .where(
            Transaction.user_id == user_id,
            Transaction.month == month,
            Transaction.kind == "expense",
        )
    )

    if selected_category is not None:
        query = query.where(Transaction.category_id == selected_category.id)

    if search_term is not None:
        pattern = _escape_like_pattern(search_term)
        query = query.where(
            or_(
                Transaction.merchant.ilike(pattern, escape="\\"),
                Transaction.ai_reasoning.ilike(pattern, escape="\\"),
                Category.name.ilike(pattern, escape="\\"),
            )
        )

    rows = db.execute(
        query.order_by(Transaction.date.desc(), Transaction.id.desc())
    ).all()

    items = [to_transaction_item(row[0], row[1]) for row in rows]
    filtered_count = len(rows)
    filtered_spent_decimal = sum((Decimal(row[0].amount) for row in rows), ZERO_MONEY)
    filtered_total_spent = float(quantize_money(filtered_spent_decimal))

    category_summary: CategorySpendSummary | None = None
    if selected_category is not None:
        if search_term is None:
            cat_spent = filtered_spent_decimal
            cat_count = filtered_count
        else:
            cat_stats = db.execute(
                select(
                    func.count(Transaction.id).label("tx_count"),
                    func.coalesce(func.sum(Transaction.amount), 0).label("spent"),
                ).where(
                    Transaction.user_id == user_id,
                    Transaction.month == month,
                    Transaction.kind == "expense",
                    Transaction.category_id == selected_category.id,
                )
            ).one()
            cat_count = int(cat_stats.tx_count or 0)
            cat_spent = Decimal(cat_stats.spent or 0)

        category_summary = CategorySpendSummary(
            category=to_category_ref(selected_category),
            spent=float(quantize_money(cat_spent)),
            share_percentage=compute_share_percentage(cat_spent, total_month_spent),
            transaction_count=cat_count,
            has_audit_flag=False,
        )

    return MonthTransactionsResponse(
        month=month,
        currency=profile.currency,
        total_month_transaction_count=total_month_transaction_count,
        filtered_count=filtered_count,
        filtered_total_spent=filtered_total_spent,
        category_summary=category_summary,
        items=items,
    )


@router.patch("/transactions/{transactionId}", response_model=TransactionItem)
def update_transaction_category(
    transaction_id: Annotated[str, Path(alias="transactionId")],
    payload: UpdateTransactionCategoryRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> TransactionItem:
    tx_uuid = parse_transaction_uuid(transaction_id)
    user_id = current_user.user_id

    tx = db.scalar(
        select(Transaction).where(
            Transaction.id == tx_uuid,
            Transaction.user_id == user_id,
        )
    )
    if tx is None:
        raise ApiError(
            status_code=404,
            code="TRANSACTION_NOT_FOUND",
            message="Transaction not found.",
        )

    if tx.kind != "expense":
        raise ApiError(
            status_code=400,
            code="INVALID_TRANSACTION_KIND",
            message="Only expense transactions can be categorized.",
        )

    target_category = get_accessible_category(db, user_id, payload.category_id.strip())
    if target_category is None:
        raise ApiError(
            status_code=404,
            code="CATEGORY_NOT_FOUND",
            message=f"Category '{payload.category_id}' not found.",
        )

    apply_category_assignment(tx, target_category)
    db.commit()
    db.refresh(tx)

    return to_transaction_item(tx, target_category)
