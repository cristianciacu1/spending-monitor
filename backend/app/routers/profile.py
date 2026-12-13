from decimal import Decimal
from typing import Annotated, cast

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser, get_current_user
from app.db import get_db
from app.models import MonthlyBudget, UserProfile
from app.schemas import (
    AccountProfile,
    AdvisorTone,
    FinancialProfileSettings,
    ProfileResponse,
    UpdateProfileRequest,
)
from app.services.budget import quantize_money, validate_iso_month
from app.services.common import derive_name_parts, get_or_create_profile

router = APIRouter(prefix="/api/profile", tags=["profile"])

__all__ = ["router", "derive_name_parts", "get_or_create_profile"]


def _to_profile_response(profile: UserProfile) -> ProfileResponse:
    target = float(quantize_money(Decimal(profile.default_monthly_target)))
    return ProfileResponse(
        account=AccountProfile(
            id=str(profile.user_id),
            name=profile.name,
            first_name=profile.first_name,
            initials=profile.initials,
            email=profile.email,
        ),
        financial_profile=FinancialProfileSettings(
            currency=profile.currency,
            default_monthly_target=target,
            advisor_tone=cast(AdvisorTone, profile.advisor_tone),
            location_context=profile.location_context,
        ),
    )


@router.get("", response_model=ProfileResponse)
def get_profile(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ProfileResponse:
    profile = get_or_create_profile(db, current_user)
    return _to_profile_response(profile)


@router.patch("", response_model=ProfileResponse)
def update_profile(
    payload: UpdateProfileRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ProfileResponse:
    if payload.apply_target_to_month is not None:
        validate_iso_month(payload.apply_target_to_month)

    profile = get_or_create_profile(db, current_user)

    if payload.default_monthly_target is not None:
        profile.default_monthly_target = quantize_money(payload.default_monthly_target)

    if payload.advisor_tone is not None:
        profile.advisor_tone = payload.advisor_tone

    if payload.location_context is not None:
        profile.location_context = payload.location_context.strip()

    if payload.apply_target_to_month is not None and payload.default_monthly_target is not None:
        existing_budget = db.scalar(
            select(MonthlyBudget).where(
                MonthlyBudget.user_id == profile.user_id,
                MonthlyBudget.month == payload.apply_target_to_month,
            )
        )
        if existing_budget is not None:
            existing_budget.target = profile.default_monthly_target
        else:
            db.add(
                MonthlyBudget(
                    user_id=profile.user_id,
                    month=payload.apply_target_to_month,
                    target=profile.default_monthly_target,
                )
            )

    db.commit()
    db.refresh(profile)
    return _to_profile_response(profile)
