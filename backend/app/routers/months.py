import uuid
from decimal import Decimal
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser, get_current_user
from app.constants import EXCLUDED_ITEM_META
from app.db import get_db
from app.errors import ApiError
from app.models import Category, MonthlyBudget, Transaction
from app.schemas import (
    CategorySpendSummary,
    ExcludedItemType,
    ExcludedTransactionItem,
    MonthCounts,
    MonthExcludedResponse,
    MonthNavigation,
    MonthsListItem,
    MonthsListResponse,
    MonthSummaryResponse,
    UpdateMonthBudgetRequest,
    UpdateMonthBudgetResponse,
)
from app.services.budget import (
    ZERO_MONEY,
    compute_month_budget_summary,
    compute_month_cashflow_summary,
    compute_share_percentage,
    quantize_money,
    validate_iso_month,
)
from app.services.common import get_or_create_profile, to_category_ref

router = APIRouter(prefix="/api/months", tags=["months"])


def _get_available_months(db: Session, user_id: uuid.UUID) -> list[str]:
    tx_months = set(
        db.scalars(
            select(Transaction.month).where(Transaction.user_id == user_id).distinct()
        ).all()
    )
    budget_months = set(
        db.scalars(
            select(MonthlyBudget.month).where(MonthlyBudget.user_id == user_id).distinct()
        ).all()
    )
    return sorted(tx_months | budget_months)


def _get_month_expense_total(db: Session, user_id: uuid.UUID, month: str) -> Decimal:
    total = db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.user_id == user_id,
            Transaction.month == month,
            Transaction.kind == "expense",
        )
    )
    return Decimal(total or 0)


@router.get("", response_model=MonthsListResponse)
def list_months(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> MonthsListResponse:
    profile = get_or_create_profile(db, current_user)
    user_id = profile.user_id

    available_months = _get_available_months(db, user_id)
    if not available_months:
        return MonthsListResponse(
            currency=profile.currency,
            default_month=None,
            months=[],
        )

    spent_rows = db.execute(
        select(
            Transaction.month,
            func.coalesce(func.sum(Transaction.amount), 0).label("spent"),
        )
        .where(
            Transaction.user_id == user_id,
            Transaction.kind == "expense",
        )
        .group_by(Transaction.month)
    ).all()
    spent_by_month: dict[str, Decimal] = {
        row.month: Decimal(row.spent or 0) for row in spent_rows
    }

    budget_rows = db.execute(
        select(MonthlyBudget.month, MonthlyBudget.target).where(
            MonthlyBudget.user_id == user_id
        )
    ).all()
    target_by_month: dict[str, Decimal | None] = {
        row.month: (Decimal(row.target) if row.target is not None else None)
        for row in budget_rows
    }

    items = [
        MonthsListItem(
            month=month,
            budget=compute_month_budget_summary(
                spent=spent_by_month.get(month, ZERO_MONEY),
                target=target_by_month.get(month),
            ),
        )
        for month in available_months
    ]

    return MonthsListResponse(
        currency=profile.currency,
        default_month=available_months[-1],
        months=items,
    )


@router.get("/{month}/summary", response_model=MonthSummaryResponse)
def get_month_summary(
    month: str,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> MonthSummaryResponse:
    validate_iso_month(month)
    profile = get_or_create_profile(db, current_user)
    user_id = profile.user_id

    available_months = _get_available_months(db, user_id)
    prev_month = max((m for m in available_months if m < month), default=None)
    next_month = min((m for m in available_months if m > month), default=None)

    budget_row = db.scalar(
        select(MonthlyBudget).where(
            MonthlyBudget.user_id == user_id,
            MonthlyBudget.month == month,
        )
    )
    target = Decimal(budget_row.target) if budget_row and budget_row.target is not None else None

    kind_stats = db.execute(
        select(
            Transaction.kind,
            func.count(Transaction.id).label("tx_count"),
            func.coalesce(func.sum(Transaction.amount), 0).label("total"),
        )
        .where(
            Transaction.user_id == user_id,
            Transaction.month == month,
        )
        .group_by(Transaction.kind)
    ).all()

    expense_count = 0
    total_spent = ZERO_MONEY
    total_income = ZERO_MONEY
    excluded_count = 0
    for row in kind_stats:
        row_count = int(row.tx_count or 0)
        row_total = Decimal(row.total or 0)
        if row.kind == "expense":
            expense_count = row_count
            total_spent = row_total
        else:
            excluded_count += row_count
            if row.kind == "income":
                total_income = row_total

    breakdown_rows = db.execute(
        select(
            Category,
            func.coalesce(func.sum(Transaction.amount), 0).label("spent"),
            func.count(Transaction.id).label("tx_count"),
        )
        .join(Category, Transaction.category_id == Category.id)
        .where(
            Transaction.user_id == user_id,
            Transaction.month == month,
            Transaction.kind == "expense",
        )
        .group_by(
            Category.id,
            Category.user_id,
            Category.name,
            Category.short_name,
            Category.color,
            Category.is_custom,
        )
        .having(func.sum(Transaction.amount) > 0)
    ).all()

    non_zero_rows = [
        (row[0], quantize_money(Decimal(row.spent or 0)), int(row.tx_count or 0))
        for row in breakdown_rows
        if quantize_money(Decimal(row.spent or 0)) > ZERO_MONEY
    ]
    non_zero_rows.sort(key=lambda item: (-item[1], item[0].name))

    category_breakdown = [
        CategorySpendSummary(
            category=to_category_ref(category),
            spent=float(cat_spent),
            share_percentage=compute_share_percentage(cat_spent, total_spent),
            transaction_count=tx_count,
            has_audit_flag=False,
        )
        for category, cat_spent, tx_count in non_zero_rows
    ]

    return MonthSummaryResponse(
        month=month,
        currency=profile.currency,
        navigation=MonthNavigation(prev_month=prev_month, next_month=next_month),
        budget=compute_month_budget_summary(total_spent, target),
        cashflow=compute_month_cashflow_summary(total_income, total_spent),
        counts=MonthCounts(
            transactions=expense_count,
            excluded=excluded_count,
            open_audits=0,
        ),
        category_breakdown=category_breakdown,
    )


@router.put("/{month}/budget", response_model=UpdateMonthBudgetResponse)
def update_month_budget(
    month: str,
    payload: UpdateMonthBudgetRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UpdateMonthBudgetResponse:
    validate_iso_month(month)

    quantized_target: Decimal | None = None
    if payload.target is not None:
        quantized_target = quantize_money(payload.target)
        if quantized_target <= ZERO_MONEY:
            raise ApiError(
                status_code=400,
                code="INVALID_BUDGET_TARGET",
                message="Budget target must be greater than 0.",
            )

    profile = get_or_create_profile(db, current_user)
    user_id = profile.user_id

    existing_budget = db.scalar(
        select(MonthlyBudget).where(
            MonthlyBudget.user_id == user_id,
            MonthlyBudget.month == month,
        )
    )
    if existing_budget is not None:
        existing_budget.target = quantized_target
    else:
        db.add(
            MonthlyBudget(
                user_id=user_id,
                month=month,
                target=quantized_target,
            )
        )

    db.commit()

    total_spent = _get_month_expense_total(db, user_id, month)
    return UpdateMonthBudgetResponse(
        month=month,
        currency=profile.currency,
        budget=compute_month_budget_summary(total_spent, quantized_target),
    )


@router.get("/{month}/excluded", response_model=MonthExcludedResponse)
def get_month_excluded(
    month: str,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> MonthExcludedResponse:
    validate_iso_month(month)
    profile = get_or_create_profile(db, current_user)
    user_id = profile.user_id

    excluded_rows = db.scalars(
        select(Transaction)
        .where(
            Transaction.user_id == user_id,
            Transaction.month == month,
            Transaction.kind != "expense",
        )
        .order_by(Transaction.date.desc(), Transaction.id.desc())
    ).all()

    items: list[ExcludedTransactionItem] = []
    for tx in excluded_rows:
        type_label, display_sign = EXCLUDED_ITEM_META.get(
            tx.kind,
            (tx.kind.replace("_", " ").capitalize(), ""),
        )
        items.append(
            ExcludedTransactionItem(
                id=str(tx.id),
                date=tx.date.isoformat(),
                merchant=tx.merchant,
                amount=float(quantize_money(Decimal(tx.amount))),
                type=cast(ExcludedItemType, tx.kind),
                type_label=type_label,
                display_sign=cast(Literal["+", ""], display_sign),
            )
        )

    return MonthExcludedResponse(
        month=month,
        currency=profile.currency,
        items=items,
    )
