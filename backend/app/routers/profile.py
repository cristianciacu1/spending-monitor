import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, cast

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser, get_current_user
from app.db import get_db
from app.errors import ApiError
from app.models import MonthlyBudget, UserProfile
from app.schemas import (
    AccountProfile,
    AdvisorTone,
    FinancialProfileSettings,
    ProfileResponse,
    UpdateProfileRequest,
)

router = APIRouter(prefix="/api/profile", tags=["profile"])

ISO_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
TWO_PLACES = Decimal("0.01")


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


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


def _to_profile_response(profile: UserProfile) -> ProfileResponse:
    target = float(_quantize_money(Decimal(profile.default_monthly_target)))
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
    if payload.apply_target_to_month is not None and not ISO_MONTH_RE.match(
        payload.apply_target_to_month
    ):
        raise ApiError(
            status_code=400,
            code="INVALID_MONTH",
            message="Month must be in YYYY-MM format.",
        )

    profile = get_or_create_profile(db, current_user)

    if payload.default_monthly_target is not None:
        profile.default_monthly_target = _quantize_money(payload.default_monthly_target)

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
