import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser, get_current_user
from app.constants import (
    CUSTOM_CATEGORY_PALETTE,
    FALLBACK_CATEGORY_ID,
    PREDEFINED_CATEGORY_ORDER,
)
from app.db import get_db
from app.errors import ApiError
from app.models import Category, Transaction
from app.schemas import (
    CategoriesCatalogResponse,
    CreateCategoryRequest,
    CreateCategoryResponse,
    DeleteCategoryResponse,
)
from app.services.common import (
    apply_category_assignment,
    get_or_create_profile,
    parse_transaction_uuid,
    to_category_ref,
    to_transaction_item,
)

router = APIRouter(prefix="/api/categories", tags=["categories"])


def _generate_unique_category_id(db: Session, name: str) -> str:
    base_slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "custom"
    if db.get(Category, base_slug) is None:
        return base_slug

    while True:
        candidate = f"{base_slug}-{uuid.uuid4().hex[:8]}"
        if db.get(Category, candidate) is None:
            return candidate


def _pick_next_palette_color(existing_custom: list[Category]) -> str:
    used_colors = {cat.color.lower() for cat in existing_custom}
    for color in CUSTOM_CATEGORY_PALETTE:
        if color.lower() not in used_colors:
            return color
    return CUSTOM_CATEGORY_PALETTE[len(existing_custom) % len(CUSTOM_CATEGORY_PALETTE)]


@router.get("", response_model=CategoriesCatalogResponse)
def list_categories(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CategoriesCatalogResponse:
    user_id = current_user.user_id

    custom_rows = db.scalars(
        select(Category)
        .where(Category.user_id == user_id, Category.is_custom.is_(True))
        .order_by(func.lower(Category.name), Category.id)
    ).all()

    predefined_rows = list(
        db.scalars(
            select(Category).where(Category.user_id.is_(None), Category.is_custom.is_(False))
        ).all()
    )
    predefined_rows.sort(
        key=lambda cat: (PREDEFINED_CATEGORY_ORDER.get(cat.id, 999), cat.name)
    )

    return CategoriesCatalogResponse(
        custom=[to_category_ref(cat) for cat in custom_rows],
        predefined=[to_category_ref(cat) for cat in predefined_rows],
    )


@router.post("", response_model=CreateCategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CreateCategoryRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CreateCategoryResponse:
    cleaned_name = " ".join(payload.name.split())
    if not cleaned_name:
        raise ApiError(
            status_code=400,
            code="INVALID_CATEGORY_NAME",
            message="Category name must not be empty.",
        )

    profile = get_or_create_profile(db, current_user)
    user_id = profile.user_id

    duplicate = db.scalar(
        select(Category).where(
            or_(Category.user_id.is_(None), Category.user_id == user_id),
            func.lower(Category.name) == cleaned_name.lower(),
        )
    )
    if duplicate is not None:
        raise ApiError(
            status_code=409,
            code="CATEGORY_ALREADY_EXISTS",
            message=f"Category '{cleaned_name}' already exists.",
        )

    tx_to_assign: Transaction | None = None
    if payload.assign_to_transaction_id is not None:
        tx_uuid = parse_transaction_uuid(payload.assign_to_transaction_id)
        tx_to_assign = db.scalar(
            select(Transaction).where(
                Transaction.id == tx_uuid,
                Transaction.user_id == user_id,
            )
        )
        if tx_to_assign is None:
            raise ApiError(
                status_code=404,
                code="TRANSACTION_NOT_FOUND",
                message="Transaction not found.",
            )
        if tx_to_assign.kind != "expense":
            raise ApiError(
                status_code=400,
                code="INVALID_TRANSACTION_KIND",
                message="Only expense transactions can be categorized.",
            )

    existing_custom = list(
        db.scalars(
            select(Category).where(Category.user_id == user_id, Category.is_custom.is_(True))
        ).all()
    )
    category_id = _generate_unique_category_id(db, cleaned_name)
    color = _pick_next_palette_color(existing_custom)

    new_category = Category(
        id=category_id,
        user_id=user_id,
        name=cleaned_name,
        short_name=cleaned_name,
        color=color,
        is_custom=True,
    )
    db.add(new_category)
    try:
        db.flush()
        if tx_to_assign is not None:
            apply_category_assignment(tx_to_assign, new_category)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="CATEGORY_ALREADY_EXISTS",
            message=f"Category '{cleaned_name}' already exists.",
        ) from exc

    db.refresh(new_category)
    updated_tx = None
    if tx_to_assign is not None:
        db.refresh(tx_to_assign)
        updated_tx = to_transaction_item(tx_to_assign, new_category)

    return CreateCategoryResponse(
        category=to_category_ref(new_category),
        updated_transaction=updated_tx,
    )


@router.delete("/{categoryId}", response_model=DeleteCategoryResponse)
def delete_category(
    category_id: Annotated[str, Path(alias="categoryId")],
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DeleteCategoryResponse:
    category = db.get(Category, category_id)
    if category is None:
        raise ApiError(
            status_code=404,
            code="CATEGORY_NOT_FOUND",
            message=f"Category '{category_id}' not found.",
        )

    if category.user_id is None or not category.is_custom:
        raise ApiError(
            status_code=400,
            code="CANNOT_DELETE_PREDEFINED_CATEGORY",
            message="Predefined categories cannot be deleted.",
        )

    if category.user_id != current_user.user_id:
        raise ApiError(
            status_code=404,
            code="CATEGORY_NOT_FOUND",
            message=f"Category '{category_id}' not found.",
        )

    fallback = db.get(Category, FALLBACK_CATEGORY_ID)
    affected_transactions = list(
        db.scalars(
            select(Transaction).where(
                Transaction.user_id == current_user.user_id,
                Transaction.category_id == category.id,
            )
        ).all()
    )

    for tx in affected_transactions:
        tx.category_id = FALLBACK_CATEGORY_ID
        tx.is_custom_rule = False
        if fallback is not None:
            tx.ai_reasoning = (
                f"Reassigned to {fallback.name} after deleting custom category '{category.name}'."
            )
            tx.short_reasoning = f"Reassigned to {fallback.name}"

    db.delete(category)
    db.commit()

    return DeleteCategoryResponse(
        deleted_category_id=category_id,
        reassigned_to_category_id=FALLBACK_CATEGORY_ID,
        reassigned_transaction_count=len(affected_transactions),
    )
