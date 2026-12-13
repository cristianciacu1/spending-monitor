import re
import uuid
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser
from app.errors import ApiError
from app.models import Category, Transaction, UserProfile
from app.schemas import CategoryRef, TransactionItem
from app.services.budget import quantize_money


def derive_name_parts(full_name: str | None, email: str) -> tuple[str, str, str]:
    cleaned_name = " ".join((full_name or "").split())

    if not cleaned_name and email:
        local_part = email.split("@", 1)[0]
        tokens = [token for token in re.split(r"[._\-+\s]+", local_part) if token]
        cleaned_name = " ".join(token.capitalize() for token in tokens)

    if not cleaned_name:
        cleaned_name = "Ledgerly User"

    parts = [part for part in cleaned_name.split() if part]
    first_name = parts[0]

    if len(parts) >= 2:
        initials = (parts[0][0] + parts[-1][0]).upper()
    else:
        initials = parts[0][:2].upper()

    return cleaned_name, first_name, initials[:4]


def get_or_create_profile(db: Session, user: AuthenticatedUser) -> UserProfile:
    profile = db.get(UserProfile, user.user_id)
    if profile is not None:
        return profile

    name, first_name, initials = derive_name_parts(user.full_name, user.email)
    profile = UserProfile(
        user_id=user.user_id,
        email=user.email,
        name=name,
        first_name=first_name,
        initials=initials,
        currency="EUR",
        default_monthly_target=Decimal("1500.00"),
        advisor_tone="Direct",
        location_context="",
    )
    db.add(profile)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.get(UserProfile, user.user_id)
        if existing is not None:
            return existing
        raise
    db.refresh(profile)
    return profile


def get_accessible_category(
    db: Session,
    user_id: uuid.UUID,
    category_id: str,
) -> Category | None:
    return db.scalar(
        select(Category).where(
            Category.id == category_id,
            or_(Category.user_id.is_(None), Category.user_id == user_id),
        )
    )


def parse_transaction_uuid(transaction_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(transaction_id)
    except ValueError as exc:
        raise ApiError(
            status_code=404,
            code="TRANSACTION_NOT_FOUND",
            message="Transaction not found.",
        ) from exc


def to_category_ref(category: Category) -> CategoryRef:
    return CategoryRef(
        id=category.id,
        name=category.name,
        short_name=category.short_name,
        color=category.color,
        is_custom=category.is_custom,
    )


def to_transaction_item(tx: Transaction, category: Category) -> TransactionItem:
    return TransactionItem(
        id=str(tx.id),
        month=tx.month,
        date=tx.date.isoformat(),
        merchant=tx.merchant,
        amount=float(quantize_money(Decimal(tx.amount))),
        category=to_category_ref(category),
        ai_reasoning=tx.ai_reasoning,
        short_reasoning=tx.short_reasoning,
        is_audit_flagged=False,
        is_custom_rule=tx.is_custom_rule,
    )


def apply_category_assignment(tx: Transaction, category: Category) -> None:
    tx.category_id = category.id
    if category.is_custom:
        tx.is_custom_rule = True
        tx.ai_reasoning = f"Assigned to your saved custom category '{category.name}'."
        tx.short_reasoning = "Saved custom rule"
    else:
        tx.is_custom_rule = False
        tx.ai_reasoning = f"Updated to {category.name} by you."
        tx.short_reasoning = f"Categorized as {category.name}"
