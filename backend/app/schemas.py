from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

AdvisorTone = Literal["Direct", "Supportive", "Analytical"]
BudgetStatus = Literal["on_track", "over_budget", "no_budget"]
CashflowStatus = Literal["positive", "break_even", "deficit", "no_income"]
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


class MonthCashflowSummary(ApiModel):
    income: float
    saved: float | None
    savings_rate_percentage: float | None
    status: CashflowStatus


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


# ---------------------------------------------------------------------------
# Months & Budgets
# ---------------------------------------------------------------------------


class MonthNavigation(ApiModel):
    prev_month: str | None
    next_month: str | None


class MonthCounts(ApiModel):
    transactions: int
    excluded: int
    open_audits: int = 0


class MonthSummaryResponse(ApiModel):
    month: str
    currency: str
    navigation: MonthNavigation
    budget: MonthBudgetSummary
    cashflow: MonthCashflowSummary
    counts: MonthCounts
    category_breakdown: list[CategorySpendSummary]


class MonthsListItem(ApiModel):
    month: str
    budget: MonthBudgetSummary


class MonthsListResponse(ApiModel):
    currency: str
    default_month: str | None
    months: list[MonthsListItem]


class UpdateMonthBudgetRequest(ApiModel):
    target: Annotated[Decimal, Field(gt=0)] | None


class UpdateMonthBudgetResponse(ApiModel):
    month: str
    currency: str
    budget: MonthBudgetSummary


class MonthExcludedResponse(ApiModel):
    month: str
    currency: str
    items: list[ExcludedTransactionItem]


# ---------------------------------------------------------------------------
# Transactions & Categories
# ---------------------------------------------------------------------------


class MonthTransactionsResponse(ApiModel):
    month: str
    currency: str
    total_month_transaction_count: int
    filtered_count: int
    filtered_total_spent: float
    category_summary: CategorySpendSummary | None
    items: list[TransactionItem]


class UpdateTransactionCategoryRequest(ApiModel):
    category_id: str = Field(min_length=1)


class CategoriesCatalogResponse(ApiModel):
    custom: list[CategoryRef]
    predefined: list[CategoryRef]


class CreateCategoryRequest(ApiModel):
    name: str
    assign_to_transaction_id: str | None = None


class CreateCategoryResponse(ApiModel):
    category: CategoryRef
    updated_transaction: TransactionItem | None


class DeleteCategoryResponse(ApiModel):
    deleted_category_id: str
    reassigned_to_category_id: str
    reassigned_transaction_count: int


# ---------------------------------------------------------------------------
# PDF Statement Upload
# ---------------------------------------------------------------------------


class PdfImportSummary(ApiModel):
    imported_expenses: int
    excluded_items: int
    skipped_duplicates: int


class PdfImportResponse(ApiModel):
    import_id: str
    status: Literal["completed"] = "completed"
    file_name: str
    detected_bank: str | None
    latest_month: str | None
    affected_months: list[str]
    summary: PdfImportSummary
