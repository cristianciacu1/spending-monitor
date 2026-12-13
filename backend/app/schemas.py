from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

AdvisorTone = Literal["Direct", "Supportive", "Analytical"]
BudgetStatus = Literal["on_track", "over_budget", "no_budget"]
ExcludedItemType = Literal["income", "refund", "internal_transfer"]


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


# ---------------------------------------------------------------------------
# Errors & Health
# ---------------------------------------------------------------------------


class ErrorDetail(ApiModel):
    code: str
    message: str


class ApiErrorResponse(ApiModel):
    error: ErrorDetail


class HealthResponse(ApiModel):
    status: Literal["ok"] = "ok"


# ---------------------------------------------------------------------------
# Profile & Account
# ---------------------------------------------------------------------------


class AccountProfile(ApiModel):
    id: str
    name: str
    first_name: str
    initials: str
    email: str


class FinancialProfileSettings(ApiModel):
    currency: str
    default_monthly_target: float
    advisor_tone: AdvisorTone
    location_context: str


class ProfileResponse(ApiModel):
    account: AccountProfile
    financial_profile: FinancialProfileSettings


class UpdateProfileRequest(ApiModel):
    default_monthly_target: Decimal | None = Field(default=None, gt=0)
    advisor_tone: AdvisorTone | None = None
    location_context: str | None = None
    apply_target_to_month: str | None = None


# ---------------------------------------------------------------------------
# Shared Domain Schemas (v1 Contract)
# ---------------------------------------------------------------------------


class CategoryRef(ApiModel):
    id: str
    name: str
    short_name: str
    color: str
    is_custom: bool


class MonthBudgetSummary(ApiModel):
    spent: float
    target: float | None
    remaining: float | None
    over_by: float | None
    spent_percentage: float | None
    progress_bar_percentage: float
    status: BudgetStatus


class CategorySpendSummary(ApiModel):
    category: CategoryRef
    spent: float
    share_percentage: float
    transaction_count: int
    has_audit_flag: bool = False


class TransactionItem(ApiModel):
    id: str
    month: str
    date: str
    merchant: str
    amount: float
    category: CategoryRef
    ai_reasoning: str
    short_reasoning: str | None
    is_audit_flagged: bool = False
    is_custom_rule: bool


class ExcludedTransactionItem(ApiModel):
    id: str
    date: str
    merchant: str
    amount: float
    type: ExcludedItemType
    type_label: str
    display_sign: Literal["+", ""]
