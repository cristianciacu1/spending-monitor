import re
from decimal import ROUND_HALF_UP, Decimal

from app.errors import ApiError
from app.schemas import (
    BudgetStatus,
    CashflowStatus,
    MonthBudgetSummary,
    MonthCashflowSummary,
)

ISO_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

TWO_PLACES = Decimal("0.01")
ONE_PLACE = Decimal("0.1")
ZERO_MONEY = Decimal("0.00")
ZERO_PCT = Decimal("0.0")
HUNDRED_PCT = Decimal("100.0")


def validate_iso_month(month: str) -> str:
    if not ISO_MONTH_RE.match(month):
        raise ApiError(
            status_code=400,
            code="INVALID_MONTH",
            message="Month must be in YYYY-MM format.",
        )
    return month


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def quantize_percentage(value: Decimal) -> Decimal:
    return value.quantize(ONE_PLACE, rounding=ROUND_HALF_UP)


def compute_month_budget_summary(
    spent: Decimal,
    target: Decimal | None,
) -> MonthBudgetSummary:
    spent_q = quantize_money(Decimal(spent))

    if target is None:
        return MonthBudgetSummary(
            spent=float(spent_q),
            target=None,
            remaining=None,
            over_by=None,
            spent_percentage=None,
            progress_bar_percentage=0.0,
            status="no_budget",
        )

    target_q = quantize_money(Decimal(target))
    if target_q <= ZERO_MONEY:
        return MonthBudgetSummary(
            spent=float(spent_q),
            target=None,
            remaining=None,
            over_by=None,
            spent_percentage=None,
            progress_bar_percentage=0.0,
            status="no_budget",
        )

    spent_pct = quantize_percentage((spent_q / target_q) * Decimal("100"))
    progress_bar_pct = min(max(spent_pct, ZERO_PCT), HUNDRED_PCT)

    if spent_q <= target_q:
        status: BudgetStatus = "on_track"
        remaining = quantize_money(target_q - spent_q)
        over_by = ZERO_MONEY
    else:
        status = "over_budget"
        remaining = ZERO_MONEY
        over_by = quantize_money(spent_q - target_q)

    return MonthBudgetSummary(
        spent=float(spent_q),
        target=float(target_q),
        remaining=float(remaining),
        over_by=float(over_by),
        spent_percentage=float(spent_pct),
        progress_bar_percentage=float(progress_bar_pct),
        status=status,
    )


def compute_month_cashflow_summary(
    income: Decimal,
    spent: Decimal,
) -> MonthCashflowSummary:
    income_q = quantize_money(Decimal(income))
    spent_q = quantize_money(Decimal(spent))

    if income_q <= ZERO_MONEY:
        return MonthCashflowSummary(
            income=0.0,
            saved=None,
            savings_rate_percentage=None,
            status="no_income",
        )

    saved_q = quantize_money(income_q - spent_q)
    if saved_q == ZERO_MONEY:
        saved_q = ZERO_MONEY

    savings_rate_pct = quantize_percentage((saved_q / income_q) * Decimal("100"))
    if savings_rate_pct == ZERO_PCT:
        savings_rate_pct = ZERO_PCT

    if saved_q > ZERO_MONEY:
        status: CashflowStatus = "positive"
    elif saved_q == ZERO_MONEY:
        status = "break_even"
    else:
        status = "deficit"

    return MonthCashflowSummary(
        income=float(income_q),
        saved=float(saved_q),
        savings_rate_percentage=float(savings_rate_pct),
        status=status,
    )


def compute_share_percentage(
    category_spent: Decimal,
    total_month_spent: Decimal,
) -> float:
    total_q = quantize_money(Decimal(total_month_spent))
    if total_q <= ZERO_MONEY:
        return 0.0
    cat_q = quantize_money(Decimal(category_spent))
    return float(quantize_percentage((cat_q / total_q) * Decimal("100")))
